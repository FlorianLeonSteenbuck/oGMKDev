"""The GTK window runs its own check: it scans a sample text through the controls and sees the result and the status line.
It needs a display; under build.sh it runs under xvfb-run when no display is set.
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GUI = os.path.join(HERE, "..", "gui", "app.py")


@unittest.skipUnless(os.environ.get("DISPLAY"), "needs a display: build.sh runs the tests under xvfb-run")
class GuiSelftestTests(unittest.TestCase):
    def test_the_window_scans_through_the_controls(self):
        completed = subprocess.run([sys.executable, GUI, "--selftest"], capture_output=True, text=True, timeout=120)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("selftest ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
