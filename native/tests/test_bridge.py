"""The controls and the bridge: a call reaches the backend function and brings its answer back, an unknown name and a second
registration are refused as return values, and an event reaches its listener with the payload. The controls must be
built first; build.sh does that.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gui"))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

import backend  # noqa: E402
import bridge  # noqa: E402
import host  # noqa: E402

CALLS = bridge.Calls()
EVENTS = bridge.Events()
SEEN = []


def setUpModule():
    host.install(CALLS, EVENTS)
    EVENTS.listen("scan.done", SEEN.append)


class BridgeTests(unittest.TestCase):
    def test_a_call_reaches_the_backend_and_brings_the_answer_back(self):
        answer = CALLS.call("todo.scan", "a\n# TODO: x\nb\n# FIXME: y")
        self.assertEqual(answer, "2\tTODO\t# TODO: x\n4\tFIXME\t# FIXME: y")

    def test_the_plain_backend_answers_as_the_controls_do(self):
        self.assertEqual(backend.todo_scan("# XXX: z"), "1\tXXX\t# XXX: z")

    def test_an_unknown_name_is_a_failure(self):
        self.assertIsInstance(CALLS.call("no.such.function", ""), bridge.Failure)

    def test_a_second_registration_of_the_name_is_refused(self):
        self.assertEqual(host.install(CALLS, EVENTS), 1)

    def test_an_event_reaches_its_listener_with_the_payload(self):
        SEEN.clear()
        CALLS.call("todo.scan", "# TODO: one")
        self.assertEqual(SEEN, ["1"])


if __name__ == "__main__":
    unittest.main()
