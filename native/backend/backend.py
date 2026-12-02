"""The backend of the native ogmkdev: the work the GUI asks for, by name (controls/ctl_call.h).

This file is written in the subset of Python that the PyPy translation toolchain (RPython) accepts. The same functions
run under CPython now (the tests and the Python GUI) and are meant to translate to C with backend/translate.sh. Rules
kept here: no re, json, dataclasses or other modules beyond plain text; a list holds one kind of value; the functions
take and return text, numbers and lists.
"""

KEYWORDS = ["TODO", "FIXME", "XXX", "HACK"]


def todo_scan(text):
    """The TODO-like keywords of a text, one line per hit: "line<TAB>keyword<TAB>the line without its outer spaces"."""
    hits = []
    number = 0
    for line in text.split("\n"):
        number += 1
        for keyword in KEYWORDS:
            if line.find(keyword) >= 0:
                hits.append(str(number) + "\t" + keyword + "\t" + line.strip())
                break
    return "\n".join(hits)


# Services: jobs the GUI registers by name and steps in short slices. There are no threads here: the runtime and the glue
# have no lock, so the GUI's idle loop calls service_step, and each call does one slice of every running job. Every answer
# is the status on its first line, then one line per event: "event<TAB>payload".

SERVICE_KINDS = ["todo.scan"]
SLICE = 200  # the lines one step reads: a step is a short call, so the window stays responsive
class Registry:
    def __init__(self):
        self.services = []  # the registered services, in the order of registration
        self.closed = False  # set by shutdown: nothing is registered or started afterwards


REGISTRY = Registry()  # a prebuilt instance: its fields change at run time (a module-level flag was folded to its start value)


class Service:
    def __init__(self, name, kind):
        self.name = name
        self.kind = kind
        self.running = False
        self.lines = []
        self.position = 0
        self.hits = 0
        self.waiting = []  # the latest request made while the job runs, as a list of one text; empty when none


def find_service(name):
    for service in REGISTRY.services:
        if service.name == name:
            return service
    return None


def start_job(service, text):
    service.running = True
    service.lines = text.split("\n")
    service.position = 0
    service.hits = 0
    service.waiting = []


def service_register(text):
    if REGISTRY.closed:
        return "error\tshut down"
    parts = text.split("\t")
    if len(parts) != 2:
        return "error\tname and kind expected"
    if parts[1] not in SERVICE_KINDS:
        return "error\tunknown kind"
    if find_service(parts[0]) is not None:
        return "error\tname taken"
    REGISTRY.services.append(Service(parts[0], parts[1]))
    return "ok"


def service_request(text):
    if REGISTRY.closed:
        return "error\tshut down"
    cut = text.find("\n")
    if cut < 0:
        name, payload = text, ""
    else:
        name, payload = text[:cut], text[cut + 1:]
    service = find_service(name)
    if service is None:
        return "error\tunknown service"
    if service.running:
        service.waiting = [payload]  # only the latest request waits
        return "queued"
    start_job(service, payload)
    return "started"


def scan_slice(service, events):
    lines = service.lines
    end = service.position + SLICE
    if end > len(lines):
        end = len(lines)
    for index in range(service.position, end):
        for keyword in KEYWORDS:
            if lines[index].find(keyword) >= 0:
                events.append("service.hit\t" + service.name + "\t" + str(index + 1) + "\t" + keyword + "\t"
                              + lines[index].strip())
                service.hits += 1
                break
    service.position = end
    events.append("service.progress\t" + service.name + "\t" + str(end) + "\t" + str(len(lines)))
    if end >= len(lines):
        events.append("service.done\t" + service.name + "\t" + str(service.hits))
        service.running = False
        service.lines = []
        if len(service.waiting) > 0:
            start_job(service, service.waiting[0])


def service_step():
    events = []
    busy = 0
    for service in REGISTRY.services:
        if service.running:
            scan_slice(service, events)
            if service.running:
                busy += 1
    if busy > 0:
        return "\n".join(["busy\t" + str(busy)] + events)
    return "\n".join(["idle"] + events)


def service_cancel(name):
    service = find_service(name)
    if service is None:
        return "error\tunknown service"
    if not service.running:
        return "ok"
    service.running = False
    service.lines = []
    service.position = 0
    service.waiting = []
    return "ok\nservice.cancelled\t" + name


def service_shutdown():
    REGISTRY.closed = True
    events = ["ok"]
    for service in REGISTRY.services:
        if service.running:
            service.running = False
            service.lines = []
            service.position = 0
            service.waiting = []
            events.append("service.cancelled\t" + service.name)
    return "\n".join(events)


def service_op(op, text):
    """The answer of one service call: the status on the first line, then one line per event."""
    if op == "register":
        return service_register(text)
    if op == "request":
        return service_request(text)
    if op == "step":
        return service_step()
    if op == "cancel":
        return service_cancel(text)
    if op == "shutdown":
        return service_shutdown()
    return "error\tunknown operation"
