"""The Tests tab of the frame: Run tests runs the runners of the project folder as a service and fills the tree as each one
finishes; a failing test shows as a failure with its file, and Stop without a run says so.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import os
import sys
import unittest

from ogmkdev import testing
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, write


def case_rows(frame):
    """(name, status) of every test under each runner row of the Tests tree."""
    found = []
    for runner in frame.tests_store:
        for case in runner.iterchildren():
            found.append((case[0], case[1]))
    return sorted(found)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TestsTabTests(FrameTestCase):
    def test_run_tests_fills_the_tree_with_the_runner_and_each_test(self):
        path = os.path.join(self.folder, "tests", "test_calc.py")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("import unittest\n\n"
                         "class CalcTest(unittest.TestCase):\n"
                         "    def test_adds(self):\n"
                         "        self.assertEqual(2, 1 + 1)\n\n"
                         "    def test_divides(self):\n"
                         "        self.assertEqual(3, 1 + 1)\n")
        frame = self.frame()
        frame.run_tests()
        self.assertTrue(pump_until(lambda: len(case_rows(frame)) == 2, timeout=60))
        self.assertEqual([("test_adds", "pass"), ("test_divides", "fail")], case_rows(frame))
        self.assertEqual(["unittest"], [row[0] for row in frame.tests_store])
        failing = [row for row in frame.tests_store[0].iterchildren() if row[0] == "test_divides"][0]
        self.assertTrue(failing[3].endswith("test_calc.py"), failing[3])
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60))

    def test_stop_without_a_run_says_so(self):
        frame = self.frame()
        frame.stop_tests()
        self.assertEqual("no test run is running", frame.status.get_text())

    def test_a_selected_runner_runs_alone_and_its_row_says_so(self):
        frame = self.frame()
        quick = testing.Runner("quick", self.folder, [sys.executable, "-c", "pass"], "exit")
        slow = testing.Runner("slow", self.folder, [sys.executable, "-c", "import time; time.sleep(60)"], "exit")
        frame._list_runners([quick, slow])
        services = frame._tests_services()
        frame.run_selected_test_runner()  # nothing is selected yet
        self.assertEqual("select a test runner in the Tests tab first", frame.status.get_text())
        frame.tests_view.get_selection().select_iter(frame._runner_iter(slow))
        frame.run_selected_test_runner()
        self.assertTrue(services.busy(slow))
        self.assertFalse(services.busy(quick))
        self.assertEqual("running...", frame.tests_store[frame._runner_iter(slow)][1])  # column 1 is the result
        frame.stop_selected_test_runner()
        self.assertTrue(pump_until(lambda: not services.busy(slow), timeout=10))
        self.assertEqual("stopped", frame.tests_store[frame._runner_iter(slow)][1])
        self.assertEqual("slow stopped", frame.status.get_text())

    def test_finished_runners_fill_their_rows_and_the_status_counts_them(self):
        frame = self.frame()
        passing = testing.Runner("passing", self.folder, [sys.executable, "-c", "pass"], "exit")
        failing = testing.Runner("failing", self.folder, [sys.executable, "-c", "import sys; sys.exit(1)"], "exit")
        frame._list_runners([passing, failing])
        self.assertTrue(frame._start_runner(passing))
        self.assertTrue(frame._start_runner(failing))  # side by side: neither waits for the other
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60))
        self.assertEqual("tests finished: 1 pass, 1 fail, 0 error, 0 skip", frame.status.get_text())
        self.assertEqual("1 pass", frame.tests_store[frame._runner_iter(passing)][1])
        self.assertEqual("1 fail", frame.tests_store[frame._runner_iter(failing)][1])
        self.assertEqual(1, frame.tests_store.iter_n_children(frame._runner_iter(failing)))

    def test_a_selected_test_belongs_to_its_runner_for_run_and_stop(self):
        frame = self.frame()
        quick = testing.Runner("quick", self.folder, [sys.executable, "-c", "pass"], "exit")
        frame._list_runners([quick])
        self.assertTrue(frame._start_runner(quick))
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60))
        case_row = frame.tests_store.iter_children(frame._runner_iter(quick))
        self.assertIsNotNone(case_row)
        frame.tests_view.get_selection().select_iter(case_row)  # a test row, not the runner row
        self.assertEqual("quick", frame._selected_runner().name)


CALC_TESTS = ("import time\nimport unittest\n\n"
              "class CalcTest(unittest.TestCase):\n"
              "    def test_adds(self):\n        self.assertEqual(2, 1 + 1)\n"
              "    def test_divides(self):\n        self.assertEqual(3, 1 + 1)\n"
              "    def test_slow(self):\n        time.sleep(60)\n")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TestsConfigurationTests(FrameTestCase):
    """A run configuration of unit tests: Run in the Run tab runs its runner, with its arguments, in the Tests tab."""

    def make(self, frame, name, runner="unittest", arguments="", folder="$PROJECT_DIR$"):
        dialog = frame.edit_run_configurations()
        self.addCleanup(dialog.destroy)
        dialog.choose("tests")
        dialog.name.set_text(name)
        dialog.field("RUNNER").set_text(runner)
        dialog.field("PARAMETERS").set_text(arguments)
        dialog.folder.set_text(folder)
        dialog.save()  # the Run tab lists it and selects it
        dialog.destroy()

    def test_a_configuration_runs_its_tests_with_its_arguments_in_the_tests_tab(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS)
        frame = self.frame()
        self.make(frame, "adds only", arguments="-k adds")
        frame.run_selected()
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60),
                        frame.status.get_text())
        self.assertEqual(["adds only"], [row[0] for row in frame.tests_store])
        self.assertEqual("1 pass", frame.tests_store[0][1])
        self.assertEqual([("test_adds", "pass")], case_rows(frame))
        self.assertIn("tests:adds only", frame.manage.services.names())  # a service of its own, like the runners of the folder

    def test_run_all_leaves_the_configuration_alone_and_keeps_its_row(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS.replace("time.sleep(60)", "pass"))
        frame = self.frame()
        self.make(frame, "divides only", arguments="-k divides")
        frame.run_selected()
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60))
        self.assertEqual("1 fail", frame.tests_store[0][1])
        frame.run_tests()
        self.assertTrue(pump_until(lambda: not frame._tests_services().running(), timeout=60))
        self.assertEqual(["divides only", "unittest"], sorted(row[0] for row in frame.tests_store))
        by_name = {row[0]: row[1] for row in frame.tests_store}
        self.assertEqual("1 fail", by_name["divides only"])  # the run of everything did not run it again
        self.assertEqual("2 pass, 1 fail", by_name["unittest"])

    def test_stop_in_the_run_tab_ends_the_tests_of_a_configuration(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS)
        frame = self.frame()
        self.make(frame, "slow", arguments="-k slow")
        frame.run_selected()
        runner = frame._configured_runs()[0]
        self.assertTrue(frame._tests_services().busy(runner))
        frame.stop_process()
        self.assertTrue(pump_until(lambda: not frame._tests_services().busy(runner), timeout=20))
        self.assertEqual("stopped", frame.tests_store[frame._runner_iter(runner)][1])
        self.assertEqual("test run stopped", frame.status.get_text())
        self.assertEqual([], frame._configured_runs())

    def test_a_configuration_without_tests_of_its_runner_says_so_and_starts_nothing(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS)
        frame = self.frame()
        self.make(frame, "php", runner="PHPUnit")
        frame.run_selected()
        self.assertIn("has no PHPUnit tests", frame.status.get_text())
        self.assertFalse(hasattr(frame, "tests_store") and len(frame.tests_store))
        with self.assertRaises(RuntimeError) as raised:  # the Services tab starts it, and is told why it did not start
            frame._start_run_service("php")
        self.assertIn("has no PHPUnit tests", str(raised.exception))

    def test_a_configuration_is_started_as_a_service_from_the_services_tab(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS)
        frame = self.frame()
        self.make(frame, "adds only", arguments="-k adds")
        frame._start_run_service("adds only")
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("tests finished"), timeout=60))
        self.assertEqual("1 pass", frame.tests_store[0][1])

    def test_a_configuration_cannot_be_debugged(self):
        write(self.folder, "tests/test_calc.py", CALC_TESTS)
        frame = self.frame()
        self.make(frame, "adds only", arguments="-k adds")
        frame.debug_selected()
        self.assertIn("Unit tests configurations cannot be debugged", frame.status.get_text())
        self.assertIsNone(frame._debugger)


if __name__ == "__main__":
    unittest.main()
