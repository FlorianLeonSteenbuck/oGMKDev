"""Unit-test runners (ogmkdev/testing.py): the runners a folder gets, what each run reports, the cancel of a run, and the
service that runs them. PHPUnit, CasperJS and PhantomJS are not installed here: their stand-in programs write the reports
those tools write, so the runners are tested through the same command line and the same report files."""

import os
import stat
import sys
import tempfile
import threading
import time
import unittest

from ogmkdev import testing

PYTHON = sys.executable


def which_from(found):
    return lambda name: found.get(name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def stand_in(path, body):
    write(path, "#!/bin/sh\n" + body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def wait_for(condition, timeout=20.0):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    return condition()


class FindRunnersTest(unittest.TestCase):
    def test_phpunit_is_found_from_its_configuration_and_the_command_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "phpunit.xml"), "<phpunit/>")
            runners = testing.find_runners(folder, which_from({"phpunit": "/usr/bin/phpunit"}))
            self.assertEqual(["PHPUnit"], [runner.name for runner in runners])
            self.assertEqual(["/usr/bin/phpunit", "--log-junit={report}"], runners[0].argv)
            self.assertEqual("junit", runners[0].report)

    def test_a_missing_command_is_listed_with_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "phpunit.xml.dist"), "<phpunit/>")
            runner = testing.find_runners(folder, which_from({}))[0]
            self.assertEqual([], runner.argv)
            self.assertIn("phpunit is not installed", runner.problem)

    def test_casper_tests_are_the_js_files_that_use_casper_test(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "tests", "login.js"), "casper.test.begin('login', function (test) {});")
            write(os.path.join(folder, "app.js"), "console.log('no test here');")
            runner = testing.find_runners(folder, which_from({"casperjs": "/usr/bin/casperjs"}))[0]
            self.assertEqual("CasperJS", runner.name)
            self.assertEqual(["/usr/bin/casperjs", "test", "--xunit={report}", os.path.join(folder, "tests", "login.js")],
                             runner.argv)

    def test_phantomjs_scripts_run_one_by_one(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "phantom", "check.js"), "var page = require('webpage'); phantom.exit(0);")
            runners = testing.find_runners(folder, which_from({"phantomjs": "/usr/bin/phantomjs"}))
            self.assertEqual(1, len(runners))
            self.assertEqual("exit", runners[0].report)
            self.assertEqual(["/usr/bin/phantomjs", os.path.join(folder, "phantom", "check.js")], runners[0].argv)

    def test_python_test_files_run_through_the_junit_script_or_pytest(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "tests", "test_math.py"), "import unittest\n")
            runner = testing.find_runners(folder, which_from({"python3": PYTHON}))[0]
            self.assertEqual("unittest", runner.name)
            self.assertEqual("junit", runner.report)
            self.assertIn("junit_unittest.py", runner.argv[2])
            self.assertEqual("--junit={report}", runner.argv[3])
            write(os.path.join(folder, "pytest.ini"), "[pytest]\n")
            runner = testing.find_runners(folder, which_from({"python3": PYTHON, "pytest": "/usr/bin/pytest"}))[0]
            self.assertEqual(["/usr/bin/pytest", "--junitxml={report}"], runner.argv)

    def test_node_go_rust_and_java_projects_get_their_runner(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "test", "sum.test.js"), "")
            write(os.path.join(folder, "go.mod"), "module x\n")
            write(os.path.join(folder, "Cargo.toml"), "[package]\n")
            write(os.path.join(folder, "pom.xml"), "<project/>")
            found = {runner.name: runner for runner in testing.find_runners(folder, which_from(
                {"node": "/usr/bin/node", "go": "/usr/bin/go", "cargo": "/usr/bin/cargo", "mvn": "/usr/bin/mvn"}))}
            self.assertEqual(["Node test", "go test", "cargo test", "Maven"], list(found))
            self.assertEqual(["--test", "--test-reporter=tap"], found["Node test"].argv[1:3])
            self.assertEqual(["-json", "./..."], found["go test"].argv[2:])
            self.assertEqual(os.path.join("target", "surefire-reports"), found["Maven"].report_dir)

    def test_a_folder_without_tests_has_no_runner(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "notes.txt"), "nothing")
            self.assertEqual([], testing.find_runners(folder, which_from({})))


class ReadReportsTest(unittest.TestCase):
    def test_a_junit_report_gives_pass_fail_error_and_skip(self):
        text = ('<testsuites><testsuite name="s">'
                '<testcase classname="CalcTest" name="testAdds" time="0.5"/>'
                '<testcase classname="CalcTest" name="testDivides" file="CalcTest.php" line="7">'
                '<failure message="division by zero">trace</failure></testcase>'
                '<testcase classname="CalcTest" name="testBroken"><error message="fatal">trace</error></testcase>'
                '<testcase classname="CalcTest" name="testLater"><skipped message="later"/></testcase>'
                '</testsuite></testsuites>')
        cases = testing.parse_junit(text)
        self.assertEqual([("testAdds", "pass"), ("testDivides", "fail"), ("testBroken", "error"), ("testLater", "skip")],
                         [(case.name, case.status) for case in cases])
        self.assertEqual("division by zero", cases[1].message)
        self.assertEqual(("CalcTest.php", 7), (cases[1].file, cases[1].line))
        self.assertEqual(0.5, cases[0].seconds)

    def test_an_unreadable_junit_report_is_one_error(self):
        cases = testing.parse_junit("<testsuites><testcase")
        self.assertEqual("error", cases[0].status)

    def test_tap_output_of_node_names_the_file_of_each_test(self):
        text = ("# Subtest: /work/sum.test.js\n"
                "    ok 1 - adds\n"
                "    not ok 2 - breaks\n"
                "      ---\n"
                "      error: 'expected 2'\n"
                "      ...\n"
                "    ok 3 - later # SKIP\n"
                "1..3\n")
        cases = testing.parse_tap(text)
        self.assertEqual([("adds", "pass"), ("breaks", "fail"), ("later", "skip")],
                         [(case.name, case.status) for case in cases])
        self.assertEqual("/work/sum.test.js", cases[0].suite)
        self.assertEqual("expected 2", cases[1].message)

    def test_go_json_events_give_each_test_and_a_failing_package(self):
        lines = [
            '{"Action":"run","Package":"p","Test":"TestA"}',
            '{"Action":"output","Package":"p","Test":"TestA","Output":"a_test.go:4: bad\\n"}',
            '{"Action":"fail","Package":"p","Test":"TestA","Elapsed":0.01}',
            '{"Action":"pass","Package":"p","Test":"TestB","Elapsed":0}',
            '{"Action":"fail","Package":"q"}',
            "not json at all",
        ]
        cases = testing.parse_go_json("\n".join(lines))
        self.assertEqual([("TestA", "fail"), ("TestB", "pass"), ("(package)", "fail")],
                         [(case.name, case.status) for case in cases])
        self.assertIn("bad", cases[0].message)

    def test_cargo_lines_give_ok_failed_and_ignored(self):
        text = "running 3 tests\ntest math::adds ... ok\ntest math::breaks ... FAILED\ntest math::later ... ignored\n"
        self.assertEqual([("math::adds", "pass"), ("math::breaks", "fail"), ("math::later", "skip")],
                         [(case.name, case.status) for case in testing.parse_cargo(text)])


class RunTest(unittest.TestCase):
    def test_the_unittest_runner_reports_each_test_of_the_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "tests", "test_calc.py"),
                  "import unittest\n"
                  "class CalcTest(unittest.TestCase):\n"
                  "    def test_pass(self):\n"
                  "        self.assertEqual(2, 1 + 1)\n"
                  "    def test_fail(self):\n"
                  "        self.assertEqual(3, 1 + 1)\n"
                  "    @unittest.skip('later')\n"
                  "    def test_skip(self):\n"
                  "        pass\n")
            runner = testing.find_runners(folder, which_from({"python3": PYTHON}))[0]
            result = testing.run_runner(runner)
            self.assertEqual("", result.problem)
            self.assertEqual({"test_pass": "pass", "test_fail": "fail", "test_skip": "skip"},
                             {case.name: case.status for case in result.cases})
            failing = [case for case in result.cases if case.name == "test_fail"][0]
            self.assertIn("AssertionError", failing.message)
            self.assertTrue(failing.file.endswith("test_calc.py"))

    def test_a_python_script_run_reports_its_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            ok = testing.run_runner(testing.Runner("ok", folder, [PYTHON, "-c", "print('hi')"], "exit"))
            bad = testing.run_runner(testing.Runner("bad", folder, [PYTHON, "-c", "import sys; sys.exit(3)"], "exit"))
            self.assertEqual([("ok", "pass")], [(case.name, case.status) for case in ok.cases])
            self.assertEqual([("bad", "fail")], [(case.name, case.status) for case in bad.cases])
            self.assertEqual(3, bad.exit_code)

    def test_a_command_that_is_missing_is_a_problem_not_a_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            result = testing.run_runner(testing.Runner("gone", folder, ["/no/such/tool"], "exit"))
            self.assertIn("could not start", result.problem)

    def test_a_cancel_ends_the_run_at_once(self):
        with tempfile.TemporaryDirectory() as folder:
            cancel = threading.Event()
            threading.Timer(0.3, cancel.set).start()
            started = time.monotonic()
            result = testing.run_runner(testing.Runner("sleep", folder, [PYTHON, "-c", "import time; time.sleep(60)"],
                                                       "exit"), cancel)
            self.assertEqual("cancelled", result.problem)
            self.assertLess(time.monotonic() - started, 10)

    def test_the_stand_ins_of_phpunit_casper_and_phantomjs_report_through_their_runners(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as bin_dir:
            phpunit = stand_in(os.path.join(bin_dir, "phpunit"),
                               'for arg in "$@"; do case "$arg" in --log-junit=*) report="${arg#--log-junit=}";; esac; done\n'
                               'cat > "$report" <<XML\n<testsuites><testsuite name="CalcTest">\n'
                               '<testcase classname="CalcTest" name="testAdds"/>\n'
                               '<testcase classname="CalcTest" name="testDivides"><failure message="boom">x</failure>'
                               '</testcase></testsuite></testsuites>\nXML\nexit 1\n')
            casper = stand_in(os.path.join(bin_dir, "casperjs"),
                              'for arg in "$@"; do case "$arg" in --xunit=*) report="${arg#--xunit=}";; esac; done\n'
                              'cat > "$report" <<XML\n<testsuites><testsuite name="login">\n'
                              '<testcase classname="login" name="shows the form"/></testsuite></testsuites>\nXML\nexit 0\n')
            phantom = stand_in(os.path.join(bin_dir, "phantomjs"), "exit 0\n")
            write(os.path.join(folder, "phpunit.xml"), "<phpunit/>")
            write(os.path.join(folder, "tests", "login.js"), "casper.test.begin('login', function (test) {});")
            write(os.path.join(folder, "phantom", "check.js"), "phantom.exit(0);")
            found = {"phpunit": phpunit, "casperjs": casper, "phantomjs": phantom}
            statuses = {}
            for runner in testing.find_runners(folder, which_from(found)):
                result = testing.run_runner(runner)
                statuses[runner.name] = [(case.name, case.status) for case in result.cases]
            self.assertEqual([("testAdds", "pass"), ("testDivides", "fail")], statuses["PHPUnit"])
            self.assertEqual([("shows the form", "pass")], statuses["CasperJS"])
            self.assertEqual([("PhantomJS phantom/check.js", "pass")], statuses["PhantomJS phantom/check.js"])


class ServiceTest(unittest.TestCase):
    def test_a_runner_service_hands_its_run_over(self):
        done = []
        service = testing.RunnerService(lambda result, error: done.append((result, error)))
        service.request(testing.Runner("one", ".", [PYTHON, "-c", "import sys; sys.exit(2)"], "exit"))
        self.assertTrue(wait_for(lambda: done))
        result, error = done[0]
        self.assertIsNone(error)
        self.assertEqual("one", result.runner.name)
        self.assertEqual({"pass": 0, "fail": 1, "error": 0, "skip": 0}, testing.counts([result]))
        service.shutdown()

    def test_runners_run_side_by_side_and_each_is_started_and_stopped_alone(self):
        finished = []
        services = testing.RunnerServices(lambda runner, result, error: finished.append((runner.name, error)))
        long = testing.Runner("long", ".", [PYTHON, "-c", "import time; time.sleep(60)"], "exit")
        quick = testing.Runner("quick", ".", [PYTHON, "-c", "pass"], "exit")
        self.assertTrue(services.spawn(long))
        self.assertTrue(services.spawn(quick))  # it does not wait for the long run
        self.assertTrue(wait_for(lambda: finished == [("quick", None)]))
        self.assertTrue(services.busy(long))
        self.assertEqual(1, services.running())
        self.assertFalse(services.spawn(long))  # it runs already
        services.cancel(long)
        self.assertTrue(wait_for(lambda: not services.busy(long), timeout=10))
        self.assertEqual([("quick", None)], finished)  # the cancelled run publishes nothing
        self.assertTrue(services.spawn(quick))  # a runner that has finished starts again
        self.assertTrue(wait_for(lambda: len(finished) == 2))
        services.shutdown()
        self.assertFalse(services.spawn(quick))  # no run starts after the shutdown

    def test_a_cancelled_run_publishes_nothing(self):
        done = []
        service = testing.RunnerService(lambda result, error: done.append((result, error)))
        service.request(testing.Runner("long", ".", [PYTHON, "-c", "import time; time.sleep(60)"], "exit"))
        self.assertTrue(wait_for(lambda: service.busy))
        time.sleep(0.2)
        service.cancel()
        self.assertTrue(wait_for(lambda: not service.busy, timeout=10))
        service.shutdown()
        self.assertEqual([], done)


if __name__ == "__main__":
    unittest.main()
