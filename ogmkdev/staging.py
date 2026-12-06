"""The Staging tool: the machines of a project, what runs on them, and starting and stopping it. Nothing else.

A machine is a connection (``ogmkdev/podman.py``) to the Podman API of a computer: its own socket, an ssh tunnel to another computer's
socket, or a tcp port. On it the tool sees the pods and the containers, as the service lists them, and a container or a pod can be
started or stopped. It removes, kills, pauses and pulls nothing: it is no Podman client, it brings a staging up and takes it down.

``look`` asks one machine and never raises: a machine that cannot be reached is a ``Machine`` that says why. ``Staging`` holds a client
for each connection (an ssh tunnel is kept for the calls that follow), asks all machines at once, and does an action on one. Both may
take a while, so ``StagingService`` runs them in a thread of its own (``ogmkdev.service.Service``); the frame shows what it delivers.
This module has no GTK.
"""

from __future__ import annotations

import concurrent.futures
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from .podman import READ_TIMEOUT, Client, Connection, PodmanError
from .service import Cancelled, Deliver, Service

# What the service says a container or a pod is (lower case). Something of it runs, or it does not; a state this list does not
# know (a new Podman) can be neither started nor stopped.
UP = ("running", "paused", "degraded")
DOWN = ("stopped", "exited", "created", "configured", "initialized", "error", "degraded")
READY, UNREACHABLE, UNKNOWN = "ready", "unreachable", "unknown"  # what is known of a machine


@dataclass(frozen=True)
class Thing:
    """A pod or a container of a machine."""

    kind: str                       # pod | container
    name: str
    state: str                      # running, exited, created, paused, degraded ...: the word of the service, in lower case
    image: str = ""
    ports: str = ""                 # "8080→80": what is published
    exit_code: int = 0
    since: float = 0.0              # when it started (running), or ended (exited): seconds since 1970, 0 when it never did
    pod: str = ""                   # the pod a container is in
    members: Tuple["Thing", ...] = ()   # the containers of a pod (its infra container left out)

    @property
    def up(self) -> bool:
        """Whether something of it runs: what the check mark of the tree shows (a stop is what it takes away)."""
        return self.state in UP

    @property
    def can_start(self) -> bool:
        return self.state in DOWN

    @property
    def can_stop(self) -> bool:
        return self.state in UP

    def describe(self, now: Optional[float] = None) -> str:
        """The thing in a sentence, for the line under the tree: ``web: running for 2 hours, image nginx:1.27, ports 8080→80``."""
        now = time.time() if now is None else now
        if self.state == "running" and self.since:
            text = f"{self.kind} {self.name}: running for {span(now - self.since)}"
        elif self.state in ("exited", "stopped") and self.kind == "container":
            code = f" with code {self.exit_code}" if self.exit_code else ""
            text = f"{self.kind} {self.name}: {self.state}{code}" + (f", {span(now - self.since)} ago" if self.since else "")
        else:
            text = f"{self.kind} {self.name}: {self.state}"
        if self.members:
            text += f", {sum(1 for member in self.members if member.up)} of {len(self.members)} containers running"
        for label, value in (("image", self.image), ("ports", self.ports), ("pod", self.pod)):
            if value:
                text += f", {label} {value}"
        return text


@dataclass(frozen=True)
class Machine:
    """A machine, as it was when it was asked last."""

    connection: Connection
    state: str = UNKNOWN            # ready | unreachable | unknown (not asked yet)
    version: str = ""               # the version of its Podman API
    problem: str = ""               # why it is unreachable
    pods: Tuple[Thing, ...] = ()
    containers: Tuple[Thing, ...] = ()  # the containers that are in no pod

    @property
    def name(self) -> str:
        return self.connection.name

    def things(self) -> Iterator[Thing]:
        """Every pod, every container in a pod, and every other container."""
        for pod in self.pods:
            yield pod
            yield from pod.members
        yield from self.containers

    def find(self, kind: str, name: str) -> Optional[Thing]:
        return next((thing for thing in self.things() if thing.kind == kind and thing.name == name), None)

    def counts(self) -> Tuple[int, int]:
        """How many containers run, and how many there are."""
        containers = [thing for thing in self.things() if thing.kind == "container"]
        return sum(1 for thing in containers if thing.up), len(containers)

    def summary(self) -> str:
        """The word of the machine in the tree: ``Podman 4.9.3, 2 of 4 containers running``, or why it is not reachable."""
        if self.state == UNREACHABLE:
            return UNREACHABLE
        if self.state == UNKNOWN:
            return "not asked yet"
        running, total = self.counts()
        return f"Podman {self.version}, {running} of {total} containers running" if total else f"Podman {self.version}, no containers"


@dataclass(frozen=True)
class Outcome:
    """What came of starting or stopping something."""

    machine: str
    kind: str
    name: str
    action: str
    ok: bool
    text: str                       # one sentence: ``web stopped on eu``, or ``web on eu: the reason``


@dataclass(frozen=True)
class Report:
    """What a run of the service delivers: the machines as they are now, and what came of the actions it did first."""

    machines: Tuple[Machine, ...]
    outcomes: Tuple[Outcome, ...] = ()


def span(seconds: float) -> str:
    """A length of time in words: ``40 seconds``, ``3 minutes``, ``2 hours``, ``5 days``."""
    seconds = max(0, int(seconds))
    for unit, length in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= length:
            count = seconds // length
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return f"{seconds} second{'s' if seconds != 1 else ''}"


# ----------------------------------------------------------------------------------------------------- reading a machine


def _whole(value: Any) -> int:
    """A whole number of the service, 0 for what is none."""
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def ports_of(published: Any) -> str:
    """The published ports of a container as the service lists them (``[{"host_port": 8080, "container_port": 80, ...}]``), as
    ``8080→80``; a port that is published at no port of the machine is just ``80``, a range is ``8080-8089→80-89``, and a protocol
    other than tcp follows a slash."""
    words: List[str] = []
    for item in published if isinstance(published, list) else []:
        if not isinstance(item, dict) or not _whole(item.get("container_port")):
            continue
        host, inner, count = _whole(item.get("host_port")), _whole(item["container_port"]), max(1, _whole(item.get("range")))
        inside = f"{inner}-{inner + count - 1}" if count > 1 else str(inner)
        outside = (f"{host}-{host + count - 1}" if count > 1 else str(host)) if host else ""
        protocol = str(item.get("protocol") or "tcp")
        words.append((f"{outside}→{inside}" if outside else inside) + ("" if protocol == "tcp" else f"/{protocol}"))
    return ", ".join(words)


def _time(value: Any) -> float:
    """A time of the service: seconds since 1970; what never happened is a date before 1970 (or none)."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def container_of(item: Dict[str, Any]) -> Thing:
    names = item.get("Names") or []
    name = str(names[0]) if names else str(item.get("Id", ""))[:12]
    state = str(item.get("State") or "unknown").lower()
    return Thing("container", name, state, image=str(item.get("Image") or ""), ports=ports_of(item.get("Ports")),
                 exit_code=_whole(item.get("ExitCode")),
                 since=_time(item.get("StartedAt")) if state in UP else _time(item.get("ExitedAt")), pod=str(item.get("PodName") or ""))


def arrange(pod_items: Sequence[Dict[str, Any]], container_items: Sequence[Dict[str, Any]]) -> Tuple[Tuple[Thing, ...], Tuple[Thing, ...]]:
    """The pods (each with its containers) and the containers that are in no pod, from the lists of the service. The infra container
    of a pod is Podman's own business and is left out."""
    members: Dict[str, List[Thing]] = {str(pod.get("Name")): [] for pod in pod_items if pod.get("Name")}
    loose: List[Thing] = []
    for item in container_items:
        if item.get("IsInfra"):
            continue
        thing = container_of(item)
        (members[thing.pod] if thing.pod in members else loose).append(thing)
    named = [(str(pod["Name"]), pod) for pod in pod_items if pod.get("Name")]
    pods = tuple(Thing("pod", name, str(pod.get("Status") or "unknown").lower(),
                       members=tuple(sorted(members[name], key=lambda each: each.name.lower())))
                 for name, pod in sorted(named, key=lambda each: each[0].lower()))
    return pods, tuple(sorted(loose, key=lambda each: each.name.lower()))


def look(connection: Connection, client: Client) -> Machine:
    """Asks a machine what it has. It never raises: a machine that cannot be reached says why."""
    try:
        version = client.ping()
        pods, containers = arrange(client.list("pod"), client.list("container"))
    except PodmanError as problem:
        return Machine(connection, UNREACHABLE, problem=str(problem))
    except Exception as problem:  # a machine that answers what no Podman answers must not end the round of the others
        return Machine(connection, UNREACHABLE, problem=f"{problem.__class__.__name__}: {problem}")
    return Machine(connection, READY, version, pods=pods, containers=containers)


# ------------------------------------------------------------------------------------------------------------ the tool


class Staging:
    """The machines of the connections and the calls to them. A call may take as long as a machine takes to answer (ssh, a
    slow network), so it is not for the thread of a window: ``StagingService`` runs them."""

    def __init__(self, connections: Sequence[Connection] = (), timeout: float = READ_TIMEOUT, ssh: str = "ssh",
                 make_client: Callable[..., Client] = Client) -> None:
        self.timeout, self.ssh, self._make = timeout, ssh, make_client
        self._lock = threading.Lock()
        self._clients: Dict[str, Client] = {}
        self.connections: Tuple[Connection, ...] = ()
        self.machines: Tuple[Machine, ...] = ()
        self.connect(connections)

    def connect(self, connections: Sequence[Connection], timeout: Optional[float] = None) -> None:
        """The machines are these connections now. The client of a connection that is the same stays (and its ssh tunnel with it);
        one that changed or went is closed. A machine that was not there is not asked yet."""
        with self._lock:
            if timeout is not None and timeout != self.timeout:
                self.timeout = timeout
                self._close_clients(list(self._clients))
            self._close_clients([name for name, client in self._clients.items()
                                 if client.connection not in connections])
            self.connections = tuple(connections)
            known = {machine.name: machine for machine in self.machines if machine.connection in connections}
            self.machines = tuple(known.get(connection.name, Machine(connection)) for connection in connections)

    def _client(self, connection: Connection) -> Client:
        with self._lock:
            client = self._clients.get(connection.name)
            if client is None:
                client = self._clients[connection.name] = self._make(connection, timeout=self.timeout, ssh=self.ssh)
            return client

    def _close_clients(self, names: Sequence[str]) -> None:
        for name in names:
            client = self._clients.pop(name, None)
            if client is not None:
                client.close()

    def refresh(self, cancel: Optional[threading.Event] = None) -> Tuple[Machine, ...]:
        """Asks every machine, all at once (a machine that is slow does not hold the others back), and keeps what they answered. The
        machines keep the order of the connections."""
        connections = self.connections
        if connections:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(connections)), thread_name_prefix="staging") as pool:
                found = list(pool.map(lambda connection: look(connection, self._client(connection)), connections))
        else:
            found = []
        if cancel is not None and cancel.is_set():
            raise Cancelled("staging was cancelled")
        self.machines = tuple(found)
        return self.machines

    def act(self, machine: str, kind: str, name: str, action: str) -> Outcome:
        """Starts or stops a pod or a container of a machine. The answer says in a sentence what came of it; nothing is raised."""
        connection = next((each for each in self.connections if each.name == machine), None)
        if connection is None:
            return Outcome(machine, kind, name, action, False, f"there is no machine {machine}")
        try:
            result = self._client(connection).act(kind, name, action)
        except PodmanError as problem:
            return Outcome(machine, kind, name, action, False, f"{kind} {name} on {machine}: {problem}")
        except ValueError as problem:
            return Outcome(machine, kind, name, action, False, f"{kind} {name} on {machine}: {problem}")
        if result == "done":
            return Outcome(machine, kind, name, action, True, f"{kind} {name} {'started' if action == 'start' else 'stopped'} on {machine}")
        return Outcome(machine, kind, name, action, True,
                       f"{kind} {name} on {machine} was {'running' if action == 'start' else 'stopped'} already")

    def close(self) -> None:
        """Ends every ssh tunnel."""
        with self._lock:
            self._close_clients(list(self._clients))


class StagingService(Service):
    """The Staging tool as a background service: one job at a time (``Service``). A request asks all machines; the actions that were
    queued (``queue``) are done first, one after the other, in the order they were queued, and then the machines are asked again, so
    what is delivered is what the machines are like after them. Delivers a ``Report``."""

    label = "Staging"

    def __init__(self, deliver: Deliver, staging: Optional[Staging] = None, progress=None) -> None:
        super().__init__(deliver, progress)
        self.staging = staging if staging is not None else Staging()
        self._queued: List[Tuple[str, str, str, str]] = []
        self._queue_lock = threading.Lock()

    def queue(self, machine: str, kind: str, name: str, action: str) -> None:
        """Puts an action in the line for the next run (``request`` starts it). Nothing is queued once the service is shut down."""
        if not self.closed:
            with self._queue_lock:
                self._queued.append((machine, kind, name, action))

    def pending(self) -> int:
        with self._queue_lock:
            return len(self._queued)

    def _next(self) -> Optional[Tuple[str, str, str, str]]:
        with self._queue_lock:
            return self._queued.pop(0) if self._queued else None

    def cancel(self) -> None:
        with self._queue_lock:
            self._queued.clear()
        super().cancel()

    def shutdown(self, timeout: float = 5.0) -> None:
        with self._queue_lock:
            self._queued.clear()
        super().shutdown(timeout)
        self.staging.close()

    def request(self, connections: Sequence[Connection] = (), timeout: Optional[float] = None) -> None:  # type: ignore[override]
        super().request(tuple(connections), timeout)

    def run(self, cancel: threading.Event, connections: Sequence[Connection] = (), timeout: Optional[float] = None) -> Report:
        self.staging.connect(connections, timeout)
        outcomes: List[Outcome] = []
        while not cancel.is_set():
            item = self._next()
            if item is None:
                break
            outcomes.append(self.staging.act(*item))
        machines = self.staging.refresh(cancel)
        return Report(machines, tuple(outcomes))
