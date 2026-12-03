"""The Tests tab of the frame: Run tests runs the runners of the project folder as a service and fills the tree as each one
finishes; a failing test shows as a failure with its file, and Stop without a run says so.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import os
import sys
import unittest

from ogmkdev import testing
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until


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


if __name__ == "__main__":
    unittest.main()
