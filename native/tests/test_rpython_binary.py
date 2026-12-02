"""The RPython binary of the backend (build/rpython/target-c, built by backend/translate.sh) answers like backend.py under
CPython, on the same inputs, and fails with a usage line when it gets no text.
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BINARY = os.path.join(HERE, "..", "build", "rpython", "target-c")
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

import backend  # noqa: E402

CASES = [
    "x = 1\n# TODO: split this function\ny = 2\n# FIXME: wrong type\n",
    "nothing to see here",
    "# XXX: one\n  # HACK: two  \n",
    "",
]


@unittest.skipUnless(os.path.isfile(BINARY), "build the binary first: sh backend/translate.sh")
class RpythonBinaryTests(unittest.TestCase):
    def test_the_binary_answers_like_the_cpython_backend(self):
        for text in CASES:
            completed = subprocess.run([BINARY, text], capture_output=True, text=True, timeout=30)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(completed.stdout, backend.todo_scan(text) + "\n", repr(text))

    def test_without_text_the_binary_prints_usage_and_fails(self):
        completed = subprocess.run([BINARY], capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("usage", completed.stdout)


if __name__ == "__main__":
    unittest.main()
