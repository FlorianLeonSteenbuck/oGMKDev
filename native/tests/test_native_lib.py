"""The native libraries (build/native-lib, from native.sh) answer through the controls: the RPython backend, linked into the glue,
answers a call and emits its event. The check runs in its own process, because the call control keeps its handlers for the
life of the process.
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NATIVE = os.path.join(HERE, "..", "build", "native-lib")
CHECK = os.path.join(HERE, "..", "gui", "native_check.py")


@unittest.skipUnless(os.path.isfile(os.path.join(NATIVE, "libbackend_glue.so")),
                     "build the native libraries first: sh native.sh")
class NativeLibTests(unittest.TestCase):
    def test_the_rpython_backend_answers_through_the_controls(self):
        env = dict(os.environ, OGM_CONTROLS=NATIVE)
        completed = subprocess.run([sys.executable, CHECK], capture_output=True, text=True, timeout=120, env=env)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("native ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
