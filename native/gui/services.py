"""The services of the native backend, seen from the GUI. A service is registered by name with a kind, requested with a text,
stepped while it runs (the GUI calls step from its idle loop: the native runtime has no threads), cancelled, and shut down
with the window. The events come on the event control: service.hit, service.progress, service.done and service.cancelled.
"""

from __future__ import annotations


class Services:
    def __init__(self, calls, events):
        self.calls = calls
        self.open_hits = {}  # name -> the hit rows of the job that runs: "line<TAB>keyword<TAB>text"
        self.results = []  # (name, hit rows, hits counted) of each finished job, in the order the jobs finished
        self.cancelled = []  # the names of the services whose job was cancelled, in order
        self.progress = []  # (name, done, total) of each step, in order
        events.listen("service.hit", self._hit)
        events.listen("service.progress", self._progress)
        events.listen("service.done", self._done)
        events.listen("service.cancelled", self._cancelled)

    def register(self, name, kind):
        return self.calls.call("service.register", f"{name}\t{kind}")

    def request(self, name, text):
        return self.calls.call("service.request", f"{name}\n{text}")

    def step(self):
        """One short slice of every running job. True while a job still runs."""
        answer = self.calls.call("service.step", "")
        return isinstance(answer, str) and answer.startswith("busy")

    def cancel(self, name):
        return self.calls.call("service.cancel", name)

    def shutdown(self):
        return self.calls.call("service.shutdown", "")

    def _hit(self, payload):
        name, row = payload.split("\t", 1)
        self.open_hits.setdefault(name, []).append(row)

    def _progress(self, payload):
        name, done, total = payload.split("\t")
        self.progress.append((name, int(done), int(total)))

    def _done(self, payload):
        name, count = payload.split("\t", 1)
        self.results.append((name, self.open_hits.pop(name, []), int(count)))

    def _cancelled(self, payload):
        self.open_hits.pop(payload, None)
        self.cancelled.append(payload)
