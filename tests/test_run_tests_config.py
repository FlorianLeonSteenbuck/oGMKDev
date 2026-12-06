"""The run configurations of unit tests, without GTK: the runners a configuration makes from those its folder has (its arguments
in the command of each, before the files where the runner ends in files, its variables, its folder), what it says when there are
none, a run that gets the variables, and the -k of the unittest adapter that its arguments reach."""

import os
import sys
import tempfile
import unittest

from ogmkdev import junit_unittest, testing
from ogmkdev import runconfig as RC
from ogmkdev.outcome import Failure

PYTHON = sys.executable


def which_from(found):
    return lambda name: found.get(name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


CALC_TESTS = ("import os\nimport unittest\n\n"
              "class CalcTest(unittest.TestCase):\n"
              "    def test_adds(self):\n        self.assertEqual(2, 1 + 1)\n"
              "    def test_divides(self):\n        self.assertEqual(3, 1 + 1)\n"
              "    def test_multiplies(self):\n        self.assertEqual(4, 2 * 2)\n"
              "    def test_variable(self):\n        self.assertEqual('set', os.environ.get('OGMKDEV_PROBE'))\n")


def tests_config(runner, arguments="", working_directory=RC.DEFAULT_WORKING_DIRECTORY, envs=None, name="unit"):
    return RC.configuration(RC.TESTS, name, {"RUNNER": runner, "PARAMETERS": arguments}, working_directory, envs)


class ConfiguredRunnersTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.project = os.path.realpath(self._directory.name)

    def runners(self, config, found=None):
        return testing.configured_runners(config, self.project, which_from(found or {"python3": PYTHON}))

    def test_the_runner_of_a_configuration_is_named_for_it_and_has_its_arguments_folder_and_variables(self):
        write(os.path.join(self.project, "tests", "test_calc.py"), CALC_TESTS)
        runners = self.runners(tests_config("unittest", "-k adds -k multi", envs={"MODE": "$PROJECT_DIR$/ci"}))
        self.assertEqual(len(runners), 1)
        runner = runners[0]
        self.assertEqual(runner.name, "unit")
        self.assertEqual(runner.folder, self.project)
        self.assertEqual(runner.argv[-4:], ["-k", "adds", "-k", "multi"])
        self.assertEqual(runner.env, {"MODE": f"{self.project}/ci"})
        self.assertTrue(runner.configured)
        self.assertEqual(runner.report, "junit")

    def test_a_runner_found_in_the_folder_is_not_changed(self):
        write(os.path.join(self.project, "tests", "test_calc.py"), CALC_TESTS)
        before = testing.find_runners(self.project, which_from({"python3": PYTHON}))[0]
        self.runners(tests_config("unittest", "-k adds"))
        self.assertEqual(before.argv[-1], self.project)
        self.assertFalse(before.configured)

    def test_the_arguments_go_before_the_files_of_the_runners_that_end_in_files(self):
        write(os.path.join(self.project, "a.test.js"), "test('a', () => {})\n")
        write(os.path.join(self.project, "tests", "login.js"), "casper.test.begin('login', function (test) {});")
        which = {"node": "/usr/bin/node", "casperjs": "/usr/bin/casperjs"}
        node = self.runners(tests_config("Node test", "--test-name-pattern=a"), which)[0]
        self.assertEqual(node.argv[:4], ["/usr/bin/node", "--test", "--test-reporter=tap", "--test-name-pattern=a"])
        self.assertTrue(node.argv[-1].endswith("a.test.js"))
        casper = self.runners(tests_config("CasperJS", "--fail-fast"), which)[0]
        self.assertEqual(casper.argv[:4], ["/usr/bin/casperjs", "test", "--xunit={report}", "--fail-fast"])
        self.assertTrue(casper.argv[-1].endswith("login.js"))

    def test_the_arguments_go_after_the_command_of_the_others(self):
        write(os.path.join(self.project, "phpunit.xml"), "<phpunit/>")
        write(os.path.join(self.project, "go.mod"), "module x\n")
        write(os.path.join(self.project, "Cargo.toml"), "[package]\n")
        which = {"phpunit": "/usr/bin/phpunit", "go": "/usr/bin/go", "cargo": "/usr/bin/cargo"}
        self.assertEqual(self.runners(tests_config("PHPUnit", "--filter testAdds"), which)[0].argv,
                         ["/usr/bin/phpunit", "--log-junit={report}", "--filter", "testAdds"])
        self.assertEqual(self.runners(tests_config("go test", "-run TestAdds"), which)[0].argv,
                         ["/usr/bin/go", "test", "-json", "./...", "-run", "TestAdds"])
        self.assertEqual(self.runners(tests_config("cargo test", "adds"), which)[0].argv[-1], "adds")

    def test_a_kind_with_a_runner_for_each_script_makes_one_for_each_named_for_the_configuration_and_the_script(self):
        write(os.path.join(self.project, "a.js"), "phantom.exit()\n")
        write(os.path.join(self.project, "b.js"), "phantom.exit()\n")
        runners = self.runners(tests_config("PhantomJS", "--debug=yes", name="pages"), {"phantomjs": "/usr/bin/phantomjs"})
        self.assertEqual([runner.name for runner in runners], ["pages: PhantomJS a.js", "pages: PhantomJS b.js"])
        self.assertEqual(runners[0].argv[0], "/usr/bin/phantomjs")
        self.assertEqual(runners[0].argv[-1], "--debug=yes")  # after the script: they are the arguments of the script

    def test_a_runner_that_cannot_run_keeps_its_reason(self):
        write(os.path.join(self.project, "phpunit.xml"), "<phpunit/>")
        runner = self.runners(tests_config("PHPUnit", "--filter x"), {})[0]
        self.assertEqual(runner.argv, [])
        self.assertIn("phpunit is not installed", runner.problem)
        self.assertEqual(runner.name, "unit")

    def test_the_working_folder_is_where_the_tests_are_searched(self):
        write(os.path.join(self.project, "backend", "tests", "test_calc.py"), CALC_TESTS)
        write(os.path.join(self.project, "other", "tests", "test_other.py"), CALC_TESTS)
        runner = self.runners(tests_config("unittest", working_directory="$PROJECT_DIR$/backend"))[0]
        self.assertEqual(runner.folder, os.path.join(self.project, "backend"))
        self.assertEqual(runner.argv[-1], runner.folder)

    def test_a_configuration_that_has_no_runner_says_why(self):
        write(os.path.join(self.project, "tests", "test_calc.py"), CALC_TESTS)
        cases = (
            (RC.RunConfiguration(name="unit", type=RC.TESTS_TYPE, factory=RC.TESTS_FACTORY), "the runner is empty"),
            (tests_config("pytest"), "has no pytest tests"),
            (tests_config("unittest", working_directory="$PROJECT_DIR$/missing"), "does not exist"),
            (tests_config("unittest", "-k 'unclosed"), "no command line"),
        )
        for config, text in cases:
            made = self.runners(config)
            self.assertIsInstance(made, Failure, text)
            self.assertIn(text, str(made))
            self.assertIn("unit:", str(made))


class RunTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.project = os.path.realpath(self._directory.name)
        write(os.path.join(self.project, "tests", "test_calc.py"), CALC_TESTS)

    def run_config(self, config):
        runners = testing.configured_runners(config, self.project, which_from({"python3": PYTHON}))
        self.assertNotIsInstance(runners, Failure, runners)
        return testing.run_runner(runners[0])

    def test_the_arguments_choose_the_tests_that_run(self):
        result = self.run_config(tests_config("unittest", "-k adds -k multi"))
        self.assertEqual({case.name: case.status for case in result.cases},
                         {"test_adds": "pass", "test_multiplies": "pass"})

    def test_the_variables_of_the_configuration_reach_the_tests(self):
        without = self.run_config(tests_config("unittest", "-k test_variable"))
        self.assertEqual([case.status for case in without.cases], ["fail"])
        with_it = self.run_config(tests_config("unittest", "-k test_variable", envs={"OGMKDEV_PROBE": "set"}))
        self.assertEqual([case.status for case in with_it.cases], ["pass"])

    def test_a_runner_that_has_variables_runs_with_them_over_the_environment_of_this_program(self):
        script = "import os, sys; sys.exit(0 if os.environ.get('X') == '1' and os.environ.get('PATH') else 3)"
        ran = testing.run_runner(testing.Runner("env", self.project, [PYTHON, "-c", script], "exit", env={"X": "1"}))
        self.assertEqual(ran.exit_code, 0)
        plain = testing.run_runner(testing.Runner("env", self.project, [PYTHON, "-c", script], "exit"))
        self.assertEqual(plain.exit_code, 3)


class UnittestAdapterFilterTests(unittest.TestCase):
    def test_a_pattern_is_a_part_of_the_id_or_has_a_star(self):
        self.assertTrue(junit_unittest.matches("calc.CalcTest.test_adds", ["adds"]))
        self.assertTrue(junit_unittest.matches("calc.CalcTest.test_adds", ["nothing", "Calc"]))
        self.assertFalse(junit_unittest.matches("calc.CalcTest.test_adds", ["divides"]))
        self.assertTrue(junit_unittest.matches("calc.CalcTest.test_adds", ["*.test_a*"]))
        self.assertFalse(junit_unittest.matches("calc.CalcTest.test_adds", ["test_a*"]))  # a star pattern is the whole id

    def test_only_the_tests_that_match_run_and_are_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            write(os.path.join(folder, "tests", "test_calc.py"), CALC_TESTS)
            report = os.path.join(folder, "report.xml")
            code = junit_unittest.main([f"--junit={report}", folder, "-k", "divides"])
            self.assertEqual(code, 1)  # the one test that ran fails
            with open(report, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn('tests="1"', text)
            self.assertIn("test_divides", text)
            self.assertNotIn("test_adds", text)


if __name__ == "__main__":
    unittest.main()
