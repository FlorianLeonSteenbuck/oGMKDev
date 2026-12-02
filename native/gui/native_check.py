"""Checks the native libraries in one process: the RPython backend answers a call through the two controls and emits the
scan.done event with the number of hits. Run with OGM_CONTROLS pointing at build/native-lib (see native.sh).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

import bridge  # noqa: E402
import host_native  # noqa: E402

payloads = []
calls = bridge.Calls()
events = bridge.Events()
events.listen("scan.done", payloads.append)

status = host_native.install(bridge.CONTROLS)
if status != 0:
    print(f"native FAILED: the glue did not register todo.scan ({status})")
    sys.exit(1)

answer = calls.call("todo.scan", "x = 1\n# TODO: split\ny\n# FIXME: wrong")
expected = "2\tTODO\t# TODO: split\n4\tFIXME\t# FIXME: wrong"
ok = not isinstance(answer, bridge.Failure) and answer == expected and payloads == ["2"]
print("native ok" if ok else f"native FAILED: answer {answer!r}, events {payloads!r}")
sys.exit(0 if ok else 1)
