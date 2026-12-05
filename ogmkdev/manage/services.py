"""The service manager: every service of the program, controlled and fed the same way, without listeners and without events.

A service is anything that works on its own: an index build in a thread, a test run, a process the user started, a stream
that turns text into tokens. The manager knows them by name and gives each the same few controls, in the style of a ``ctl``
program (``systemctl``, ``rcctl``): ``status``, ``start``, ``stop``, ``restart``. Nobody registers a callback and nothing is
announced: whoever wants to know asks (``status``), and a tool that shows the services asks again at its next tick.

Data goes through **channels** (``ogmkdev.kit.channels``). A stream service has a pipe: the manager side ``send``s items in
and ``recv``s items out, one at a time and as many as there are, and the service reads and writes the other end of the pipe.
No item is a batch that is held back until it is full, and no item is an intent that asks the service to do something: it
is the data. ``ctl("send NAME text")`` and ``ctl("recv NAME 10")`` are the same thing for a person at a terminal.

Three ways to be a service:

* ``adopt`` an existing thing with a few functions (its state, how to start and stop it): the watcher of the folders, the
  process of a run configuration;
* ``adopt_job`` a ``ogmkdev.service.Service`` (a thread that does one job at a time): ``start`` makes a request and
  ``stop`` cancels it; the index build, the syntax colours and the test runs are adopted this way. The service may be
  one that its owner makes when it first needs it, and it may be left to its owner (shown, but not started by hand);
* ``stream`` a function that runs in a thread and reads and writes a pipe until it is told to stop.
"""

from __future__ import annotations

import shlex
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from ..kit import Failure, failed
from ..kit.channels import NOTHING, End, Pipe

STATES = ("idle", "running", "stopped", "failed")


@dataclass(frozen=True)
class Status:
    """What a service is now, as a plain value the manager hands out when it is asked."""

    name: str
    kind: str                         # job, process, stream or adopted
    group: str
    state: str                        # one of STATES
    detail: str = ""                  # a line: what it does now, the last error
    progress: Optional[Tuple[int, int]] = None   # (done, total) while a job reports it
    waiting_in: int = 0               # items waiting to be read by the service
    waiting_out: int = 0              # items the service wrote that nobody read yet
    sent: int = 0                     # items that went in
    received: int = 0                 # items that came out
    runs: int = 0                     # how many times it was started
    description: str = ""
    can_start: bool = False           # whether ``start`` can do anything: some services are driven by something else
    can_stop: bool = False            # whether ``stop`` can do anything


class Unit:
    """One service as the manager has it: a name, and functions that tell its state and start and stop it."""

    def __init__(self, name: str, kind: str = "adopted", group: str = "", description: str = "",
                 state: Optional[Callable[[], str]] = None, start: Optional[Callable[..., Any]] = None,
                 stop: Optional[Callable[[], Any]] = None, detail: Optional[Callable[[], str]] = None,
                 progress: Optional[Callable[[], Optional[Tuple[int, int]]]] = None,
                 pipe: Optional[Pipe] = None) -> None:
        self.name, self.kind, self.group, self.description = name, kind, group, description
        self._state, self._start, self._stop, self._detail, self._progress = state, start, stop, detail, progress
        self.pipe = pipe
        self.runs = 0
        self.last_error = ""

    def state(self) -> str:
        if self._state is None:
            return "idle"
        try:
            state = self._state()
        except Exception as problem:
            self.last_error = str(problem) or problem.__class__.__name__
            return "failed"
        return state if state in STATES else "idle"

    def status(self) -> Status:
        detail = self.last_error
        progress = None
        try:
            if self._detail is not None:
                detail = self._detail() or detail
            if self._progress is not None:
                progress = self._progress()
        except Exception as problem:
            detail = str(problem) or problem.__class__.__name__
        pipe = self.pipe
        return Status(self.name, self.kind, self.group, self.state(), detail, progress,
                      len(pipe.a_to_b) if pipe else 0, len(pipe.b_to_a) if pipe else 0,
                      pipe.a_to_b.pushed if pipe else 0, pipe.b_to_a.pulled if pipe else 0,
                      self.runs, self.description, self._start is not None, self._stop is not None)

    def start(self, *args: Any) -> Union[str, Failure]:
        if self._start is None:
            return failed(f"{self.name} cannot be started by hand")
        if self.state() == "running":
            return failed(f"{self.name} is running already")
        try:
            self._start(*args)
        except Exception as problem:
            self.last_error = str(problem) or problem.__class__.__name__
            return failed(f"{self.name}: {self.last_error}")
        self.runs += 1
        self.last_error = ""
        return "started"

    def stop(self) -> Union[str, Failure]:
        if self._stop is None:
            return failed(f"{self.name} cannot be stopped by hand")
        if self.state() != "running":
            return "not running"
        try:
            self._stop()
        except Exception as problem:
            return failed(f"{self.name}: {problem}")
        return "stopped"


class Stream:
    """A function in a thread of its own, fed and read through a pipe.

    ``target(end, stopping)`` runs until it returns, or until ``stopping`` (a ``threading.Event``) is set. ``end`` is its
    end of the pipe: ``end.recv(timeout)`` and ``end.send(item)``. A target that raises is failed; one that returns is
    finished (idle).
    """

    def __init__(self, name: str, target: Callable[[End, threading.Event], None], capacity: int = 1000,
                 overflow: str = "drop-oldest") -> None:
        self.name = name
        self.target = target
        self.pipe = Pipe(name, capacity, overflow)
        self.stopping = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.error = ""
        self.finished = False

    def alive(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self) -> None:
        if self.alive():
            return
        self.stopping.clear()
        self.error = ""
        self.finished = False
        self.thread = threading.Thread(target=self._run, name=f"stream-{self.name}", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        try:
            self.target(self.pipe.b, self.stopping)
        except Exception as problem:
            self.error = str(problem) or problem.__class__.__name__
        self.finished = True

    def stop(self, timeout: float = 5.0) -> None:
        self.stopping.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout)

    def state(self) -> str:
        if self.alive():
            return "running"
        if self.error:
            return "failed"
        return "stopped" if self.stopping.is_set() else "idle"


class Services:
    """The services of the program, by name."""

    def __init__(self) -> None:
        self._units: Dict[str, Unit] = {}
        self._streams: Dict[str, Stream] = {}

    # ----------------------------------------------------------------------------------------------- adding

    def adopt(self, name: str, *, kind: str = "adopted", group: str = "", description: str = "",
              state: Optional[Callable[[], str]] = None, start: Optional[Callable[..., Any]] = None,
              stop: Optional[Callable[[], Any]] = None, detail: Optional[Callable[[], str]] = None,
              progress: Optional[Callable[[], Optional[Tuple[int, int]]]] = None) -> Union[Unit, Failure]:
        """Takes an existing thing in as a service, with the functions that tell what it is doing and start and stop it."""
        if name in self._units:
            return failed(f"there is a service {name!r} already")
        unit = Unit(name, kind, group, description, state, start, stop, detail, progress)
        self._units[name] = unit
        return unit

    def adopt_job(self, name: str, service: Any, *, group: str = "", description: str = "",
                  arguments: Optional[Callable[[], Sequence[Any]]] = None,
                  start: Optional[Callable[..., Any]] = None, stop: Optional[Callable[[], Any]] = None,
                  startable: bool = True, stoppable: bool = True) -> Union[Unit, Failure]:
        """Takes in a ``ogmkdev.service.Service``: running while it is busy, ``start`` makes a request (with the arguments
        ``arguments()`` gives), ``stop`` cancels the job.

        ``service`` may also be a function that gives the service, or None while there is none yet: a part of the program
        that makes a service when it first needs one is adopted from the start, and the service is idle until it exists.
        ``start`` and ``stop`` replace the request and the cancel when the owner of the service has more to do than that
        (it makes the service, it tells its views); ``startable=False`` and ``stoppable=False`` leave a service to its
        owner: it is shown, and ``start`` or ``stop`` of it is refused."""
        def current() -> Any:
            return service() if callable(service) else service

        def state() -> str:
            job = current()
            if job is None:
                return "idle"
            if job.busy:
                return "running"
            return "stopped" if job.closed else "idle"

        def detail() -> str:
            job = current()
            label = getattr(getattr(job, "progress", None), "label", "")
            return label if job is not None and job.busy and label else ""

        def progress() -> Optional[Tuple[int, int]]:
            job = current()
            if job is None or not job.busy:
                return None
            total = getattr(job.progress, "total", 0)
            return (int(job.progress.done), int(total)) if total else None

        def request(*args: Any) -> None:
            job = current()
            if job is None:
                raise RuntimeError(f"{name} is not there yet")
            job.request(*(args or (arguments() if arguments else ())))

        def cancel() -> None:
            job = current()
            if job is not None:
                job.cancel()

        return self.adopt(name, kind="job", group=group, description=description, state=state,
                          start=(start or request) if startable else None,
                          stop=(stop or cancel) if stoppable else None, detail=detail, progress=progress)

    def stream(self, name: str, target: Callable[[End, threading.Event], None], *, group: str = "",
               description: str = "", capacity: int = 1000, overflow: str = "drop-oldest",
               autostart: bool = False) -> Union[Unit, Failure]:
        """A function that runs in a thread and reads and writes a pipe (see ``Stream``)."""
        if name in self._units:
            return failed(f"there is a service {name!r} already")
        stream = Stream(name, target, capacity, overflow)
        self._streams[name] = stream

        def stop() -> None:
            stream.stop()

        unit = Unit(name, "stream", group, description, state=stream.state, start=lambda *_a: stream.start(), stop=stop,
                    detail=lambda: stream.error, pipe=stream.pipe)
        self._units[name] = unit
        if autostart:
            unit.start()
        return unit

    def remove(self, name: str) -> bool:
        """Takes a service out (a running one is stopped first)."""
        unit = self._units.get(name)
        if unit is None:
            return False
        unit.stop()
        del self._units[name]
        self._streams.pop(name, None)
        return True

    # ------------------------------------------------------------------------------------------------- the ctl

    def names(self) -> List[str]:
        return list(self._units)

    def __contains__(self, name: str) -> bool:
        return name in self._units

    def status(self, name: Optional[str] = None) -> Union[List[Status], Status, Failure]:
        """The status of one service, or of all of them (a list) without a name."""
        if name is None:
            return [unit.status() for unit in self._units.values()]
        unit = self._units.get(name)
        return unit.status() if unit is not None else failed(f"there is no service {name!r}")

    def start(self, name: str, *args: Any) -> Union[str, Failure]:
        unit = self._units.get(name)
        return unit.start(*args) if unit is not None else failed(f"there is no service {name!r}")

    def stop(self, name: str) -> Union[str, Failure]:
        unit = self._units.get(name)
        return unit.stop() if unit is not None else failed(f"there is no service {name!r}")

    def restart(self, name: str, *args: Any) -> Union[str, Failure]:
        unit = self._units.get(name)
        if unit is None:
            return failed(f"there is no service {name!r}")
        stopped = unit.stop()
        if isinstance(stopped, Failure):
            return stopped
        deadline = time.monotonic() + 5.0
        while unit.state() == "running" and time.monotonic() < deadline:  # a job ends at its next check
            time.sleep(0.01)
        return unit.start(*args)

    def stop_all(self) -> List[str]:
        """Stops every service that is running, the last added first; their names."""
        stopped = []
        for unit in reversed(list(self._units.values())):
            if unit.state() == "running" and not isinstance(unit.stop(), Failure):
                stopped.append(unit.name)
        return stopped

    shutdown = stop_all

    # ------------------------------------------------------------------------------------------------ the data

    def _pipe(self, name: str) -> Union[Pipe, Failure]:
        unit = self._units.get(name)
        if unit is None:
            return failed(f"there is no service {name!r}")
        if unit.pipe is None:
            return failed(f"{name} has no channel (it is not a stream)")
        return unit.pipe

    def send(self, name: str, item: Any, timeout: float = 0.0) -> Union[bool, Failure]:
        """Puts an item into the service's channel; False when a full channel refused it."""
        pipe = self._pipe(name)
        return pipe if isinstance(pipe, Failure) else pipe.a.send(item, timeout)

    def send_all(self, name: str, items: Iterable[Any]) -> Union[int, Failure]:
        pipe = self._pipe(name)
        return pipe if isinstance(pipe, Failure) else pipe.a.send_all(items)

    def recv(self, name: str, timeout: float = 0.0) -> Any:
        """The next item the service wrote, or ``NOTHING`` (a Failure for a service without a channel)."""
        pipe = self._pipe(name)
        return pipe if isinstance(pipe, Failure) else pipe.a.recv(timeout)

    def recv_all(self, name: str) -> Union[List[Any], Failure]:
        pipe = self._pipe(name)
        return pipe if isinstance(pipe, Failure) else pipe.a.recv_all()

    def channel_stats(self, name: str) -> Union[dict, Failure]:
        pipe = self._pipe(name)
        return pipe if isinstance(pipe, Failure) else pipe.stats()

    # ---------------------------------------------------------------------------------------- the ctl language

    def ctl(self, line: str) -> str:
        """A command in the style of a ctl program, answered with text:

        ``list``, ``status [NAME]``, ``start NAME [ARGS...]``, ``stop NAME|all``, ``restart NAME``,
        ``send NAME TEXT...``, ``recv NAME [COUNT]``, ``stats NAME``, ``help``.
        """
        try:
            words = shlex.split(line)
        except ValueError as problem:
            return f"error: {problem}"
        if not words:
            return "error: no command (try help)"
        command, rest = words[0], words[1:]
        handler = {"list": self._ctl_list, "status": self._ctl_status, "start": self._ctl_start, "stop": self._ctl_stop,
                   "restart": self._ctl_restart, "send": self._ctl_send, "recv": self._ctl_recv,
                   "stats": self._ctl_stats, "help": self._ctl_help}.get(command)
        if handler is None:
            return f"error: unknown command {command!r} (try help)"
        return handler(rest)

    def _ctl_help(self, _words: Sequence[str]) -> str:
        return ("list | status [NAME] | start NAME [ARGS] | stop NAME|all | restart NAME | "
                "send NAME TEXT | recv NAME [COUNT] | stats NAME")

    def _ctl_list(self, _words: Sequence[str]) -> str:
        rows = self.status()
        if not rows:
            return "no services"
        width = max(len(row.name) for row in rows)
        return "\n".join(f"{row.name:<{width}}  {row.kind:<7} {row.state:<8} {row.detail}".rstrip() for row in rows)

    def _ctl_status(self, words: Sequence[str]) -> str:
        if not words:
            return self._ctl_list(words)
        status = self.status(words[0])
        if isinstance(status, Failure):
            return f"error: {status}"
        lines = [f"{status.name} ({status.kind}{', ' + status.group if status.group else ''}): {status.state}"]
        if status.description:
            lines.append(f"  {status.description}")
        if status.detail:
            lines.append(f"  {status.detail}")
        if status.progress:
            lines.append(f"  progress {status.progress[0]}/{status.progress[1]}")
        lines.append(f"  started {status.runs} time(s)")
        if status.kind == "stream":
            lines.append(f"  in: {status.sent} sent, {status.waiting_in} waiting; out: {status.received} taken, "
                         f"{status.waiting_out} waiting")
        return "\n".join(lines)

    def _ctl_start(self, words: Sequence[str]) -> str:
        if not words:
            return "error: start NAME [ARGS]"
        result = self.start(words[0], *words[1:])
        return f"error: {result}" if isinstance(result, Failure) else f"{words[0]}: {result}"

    def _ctl_stop(self, words: Sequence[str]) -> str:
        if not words:
            return "error: stop NAME|all"
        if words[0] == "all":
            stopped = self.stop_all()
            return "stopped: " + ", ".join(stopped) if stopped else "nothing was running"
        result = self.stop(words[0])
        return f"error: {result}" if isinstance(result, Failure) else f"{words[0]}: {result}"

    def _ctl_restart(self, words: Sequence[str]) -> str:
        if not words:
            return "error: restart NAME"
        result = self.restart(words[0], *words[1:])
        return f"error: {result}" if isinstance(result, Failure) else f"{words[0]}: {result}"

    def _ctl_send(self, words: Sequence[str]) -> str:
        if len(words) < 2:
            return "error: send NAME TEXT"
        result = self.send(words[0], " ".join(words[1:]))
        if isinstance(result, Failure):
            return f"error: {result}"
        return "sent" if result else "refused: the channel is full"

    def _ctl_recv(self, words: Sequence[str]) -> str:
        if not words:
            return "error: recv NAME [COUNT]"
        count = 1
        if len(words) > 1:
            if not words[1].isdigit():
                return "error: COUNT is a number"
            count = int(words[1])
        lines: List[str] = []
        for _ in range(count):
            item = self.recv(words[0])
            if isinstance(item, Failure):
                return f"error: {item}"
            if item is NOTHING:
                break
            lines.append(str(item))
        return "\n".join(lines) if lines else "nothing waiting"

    def _ctl_stats(self, words: Sequence[str]) -> str:
        if not words:
            return "error: stats NAME"
        stats = self.channel_stats(words[0])
        if isinstance(stats, Failure):
            return f"error: {stats}"
        parts = []
        for direction in ("a_to_b", "b_to_a"):
            s = stats[direction]
            parts.append(f"{'in ' if direction == 'a_to_b' else 'out'}: pushed {s['pushed']}, pulled {s['pulled']}, "
                         f"dropped {s['dropped']}, waiting {s['waiting']}/{s['capacity']}")
        return "\n".join(parts)

    def describe(self) -> List[str]:
        """The services as lines of text, for the overview."""
        return self._ctl_list([]).splitlines()
