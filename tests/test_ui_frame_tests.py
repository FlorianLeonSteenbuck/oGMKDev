"""The Tests tab of the frame: Run tests runs the runners of the project folder as a service and fills the tree as each one
finishes; a failing test shows as a failure with its file, and Stop without a run says so.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import os
import unittest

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


if __name__ == "__main__":
    unittest.main()
