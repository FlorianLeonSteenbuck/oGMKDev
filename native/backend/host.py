"""The CPython host of the backend: it registers the backend functions with the call control and emits their events on the
event control. Only this file knows the controls, so backend.py stays plain text code that the translation can take."""

import backend


SERVICE_CALLS = {"service.register": "register", "service.request": "request", "service.step": "step",
                 "service.cancel": "cancel", "service.shutdown": "shutdown"}


def _service_call(operation, events):
    """A service call on the Python host. The status is the answer; each event line goes to the event control, as the
    glue does it for the native library."""

    def service(text):
        lines = backend.service_op(operation, text).split("\n")
        for line in lines[1:]:
            event, _, payload = line.partition("\t")
            if event:
                events.emit(event, payload)
        return lines[0]

    return service


def install(calls, events):
    """Registers todo.scan on the call control. Returns 0, or 1 when the name is taken."""

    def todo_scan(text):
        answer = backend.todo_scan(text)
        hits = [line for line in answer.split("\n") if line] if answer else []
        events.emit("scan.done", str(len(hits)))
        return answer

    status = calls.register("todo.scan", todo_scan)
    for name, operation in SERVICE_CALLS.items():
        status = status or calls.register(name, _service_call(operation, events))
    return status
