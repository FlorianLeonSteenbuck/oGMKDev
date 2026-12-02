"""Checks the services of the backend through gui/services.py: a registered service runs its jobs in slices, queues the latest
request, reports its progress and its hits as events, and cancel and shutdown end the work.

Runs on the Python backend by default; with OGM_HOST=native it runs in the RPython library, with OGM_CONTROLS pointing at
build/native-lib (see native.sh). Prints "services ok" or the first step that failed. The check runs in its own process,
because a shutdown holds for the life of the process.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

import backend  # noqa: E402
import bridge  # noqa: E402
import services  # noqa: E402


def fail(message):
    print("services FAILED: " + message)
    sys.exit(1)


def expect(actual, expected, step):
    if actual != expected:
        fail(f"{step}: expected {expected!r}, got {actual!r}")


calls = bridge.Calls()
events = bridge.Events()
if os.environ.get("OGM_HOST") == "native":
    import host_native  # noqa: E402

    status = host_native.install(bridge.CONTROLS)
else:
    import host  # noqa: E402

    status = host.install(calls, events)
if status != 0:
    fail(f"the calls are not registered ({status})")
svc = services.Services(calls, events)

# 450 lines with a TODO on lines 1, 101, 201, 301 and 401: three slices of 200, 200 and 50 lines.
text = "\n".join("TODO item" if number % 100 == 1 else f"x = {number}" for number in range(1, 451))
expected_hits = backend.todo_scan(text).split("\n")

expect(svc.register("scanner", "todo.scan"), "ok", "register")
expect(svc.register("scanner", "todo.scan"), "error\tname taken", "register the same name again")
expect(svc.register("odd", "unknown"), "error\tunknown kind", "register an unknown kind")
expect(svc.request("missing", "x"), "error\tunknown service", "request an unknown service")
expect(svc.request("scanner", text), "started", "first request")
expect(svc.request("scanner", "# TODO: waits"), "queued", "request while the job runs")
slices = 0
while svc.step():
    slices += 1
    if slices > 20:
        fail("the jobs do not end")
expect(slices, 3, "slices of the first job, then the queued job starts")
expect(svc.progress, [("scanner", 200, 450), ("scanner", 400, 450), ("scanner", 450, 450), ("scanner", 1, 1)], "progress")
expect(svc.results, [("scanner", expected_hits, 5), ("scanner", ["1\tTODO\t# TODO: waits"], 1)], "results of both jobs")

expect(svc.register("other", "todo.scan"), "ok", "register another service")
expect(svc.request("other", text), "started", "request the other service")
expect(svc.step(), True, "one slice of the other service")
expect(svc.cancel("other"), "ok", "cancel the running job")
expect(svc.cancelled, ["other"], "cancel reports the service")
expect(svc.step(), False, "nothing runs after the cancel")
expect(svc.cancel("other"), "ok", "cancel with nothing running")
expect(len(svc.results), 2, "a cancelled job is no result")

expect(svc.request("scanner", "TODO once"), "started", "request before shutdown")
expect(svc.shutdown(), "ok", "shutdown")
expect(svc.cancelled, ["other", "scanner"], "shutdown cancels the running job")
expect(svc.request("scanner", "TODO again"), "error\tshut down", "request after shutdown")
expect(svc.register("late", "todo.scan"), "error\tshut down", "register after shutdown")
expect(svc.step(), False, "nothing runs after shutdown")
print("services ok")
