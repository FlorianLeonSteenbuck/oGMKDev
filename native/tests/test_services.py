"""The services of the backend (gui/services.py, gui/services_check.py): registration, slices, the queued request, progress,
hits, cancel and shutdown. The Python backend needs no build; the RPython library does (sh native.sh).
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NATIVE = os.path.join(HERE, "..", "build", "native-lib")
CHECK = os.path.join(HERE, "..", "gui", "services_check.py")


def run_check(**environment):
    env = dict(os.environ, **environment)
    return subprocess.run([sys.executable, CHECK], capture_output=True, text=True, timeout=120, env=env)


class PythonServiceTests(unittest.TestCase):
    def test_the_services_run_on_the_python_backend(self):
        completed = run_check(OGM_HOST="python")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("services ok", completed.stdout)


@unittest.skipUnless(os.path.isfile(os.path.join(NATIVE, "libbackend_glue.so")),
                     "build the native libraries first: sh native.sh")
class NativeServiceTests(unittest.TestCase):
    def test_the_services_run_in_the_rpython_library(self):
        completed = run_check(OGM_HOST="native", OGM_CONTROLS=NATIVE)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("services ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
