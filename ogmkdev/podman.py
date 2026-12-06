"""Podman over the socket of its API: the connections of a project, and a small client of the libpod REST API.

A connection names a machine. It is a line ``NAME=URI`` of the setting ``ogmkdev_staging_connections`` (global or of the project):

    local=unix                                 the socket of this user (``$XDG_RUNTIME_DIR/podman/podman.sock``)
    build=unix:///run/podman/podman.sock       a socket of this machine
    eu=ssh://deploy@eu.example.com/run/user/1000/podman/podman.sock?identity=~/.ssh/staging
    lab=tcp://10.0.0.7:8888                    the API service of a machine in a network that is trusted: nothing is encrypted

Nothing secret is kept anywhere. A connection holds no password, and one that names a password (``user:secret@host``) is refused, with
its reason. An ssh connection is made by the ``ssh`` program of the system, which asks nothing (``BatchMode``): the keys come from the
ssh agent or from the file ``identity=`` names (the path to it, never the key), and a host has to be known to ssh. A tcp connection has
no login at all, which is what the API service of Podman does there (``podman system service tcp:HOST:PORT``): use it inside a
network that is trusted, or reach the machine by ssh.

The client speaks the API as the service of Podman 3, 4 and 5 does (HTTP over the socket, ``/vVERSION/libpod/...``, the version being
the one the service says it has), and does what a staging machine needs: it lists the pods and the containers, and it starts and stops
them. It removes, kills and pulls nothing. It uses the standard library alone, opens a connection for every call, and so may be used
from several threads. This module has no GTK.
"""

from __future__ import annotations

import atexit
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import weakref
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import parse_qs, quote, urlencode, urlsplit

READ_TIMEOUT = 8.0      # seconds a machine may take to answer a question
ACTION_TIMEOUT = 60.0   # seconds an action may take (a container that is stopped is given its time first)
STOP_GRACE = "10"       # seconds a container or a pod is given to end by itself before the service kills it
MAX_ANSWER = 32 * 1024 * 1024  # bytes an answer may have
DEFAULT_API = "4.0.0"   # the version of the API used until the service has said which one it has
SCHEMES = ("unix", "ssh", "tcp")
SECRET_WORDS = ("password", "passwd", "pass", "pwd", "secret", "token", "key", "apikey")

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

KINDS = ("pod", "container")
ACTIONS = ("start", "stop")
ROUTES = {"container": "/containers", "pod": "/pods"}
LISTS: Dict[str, Tuple[str, Optional[Dict[str, str]]]] = {"container": ("/containers/json", {"all": "true"}), "pod": ("/pods/json", None)}
# what the service is told when it stops something (the name of the option differs between the two)
STOP_OPTIONS = {"container": {"timeout": STOP_GRACE}, "pod": {"t": STOP_GRACE}}


class PodmanError(Exception):
    """What went wrong with a machine, in words a person can act on. ``status`` is the HTTP status of an answer, else 0."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


# ----------------------------------------------------------------------------------------------------- the connections


@dataclass(frozen=True)
class Connection:
    """A machine: its name, and how to reach the socket of its Podman API."""

    name: str
    scheme: str            # unix | ssh | tcp
    path: str = ""         # the socket: of this machine (unix) or of the machine that is reached (ssh)
    host: str = ""
    port: int = 0
    user: str = ""
    identity: str = ""     # ssh: the file of the key to use (its path; the key is never read here)

    @property
    def label(self) -> str:
        """Where the machine is, in a few words: ``/run/podman/podman.sock``, ``deploy@eu.example.com``, ``10.0.0.7:8888``."""
        if self.scheme == "unix":
            return self.path
        if self.scheme == "ssh":
            return f"{self.user + '@' if self.user else ''}{self.host}{':' + str(self.port) if self.port else ''}"
        return f"{self.host}:{self.port}"

    @property
    def uri(self) -> str:
        """The connection as the setting writes it (the part after ``NAME=``)."""
        if self.scheme == "unix":
            return "unix://" + self.path
        if self.scheme == "tcp":
            return f"tcp://{self.host}:{self.port}"
        text = f"ssh://{self.user + '@' if self.user else ''}{self.host}{':' + str(self.port) if self.port else ''}{self.path}"
        return text + (f"?identity={self.identity}" if self.identity else "")

    @property
    def encrypted(self) -> bool:
        """Whether what is said stays between the two ends: a socket of this machine and an ssh tunnel do, a tcp connection does not."""
        return self.scheme != "tcp"


def default_socket() -> str:
    """The socket of the Podman API service of this user: ``$XDG_RUNTIME_DIR/podman/podman.sock`` (root: ``/run/podman/podman.sock``)."""
    if os.geteuid() == 0:
        return "/run/podman/podman.sock"
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.geteuid()}", "podman", "podman.sock")


def _secret_in(text: str) -> bool:
    return text.strip().lower() in SECRET_WORDS


def parse_connection(entry: str) -> Connection:
    """The connection a line ``NAME=URI`` names. Raises ``ValueError`` with the reason when it is none."""
    name, separator, uri = entry.partition("=")
    name, uri = name.strip(), uri.strip()
    if not separator or not name or not uri:
        raise ValueError("a connection is NAME=URI, for example local=unix or eu=ssh://deploy@host/run/user/1000/podman/podman.sock")
    if not _NAME.match(name):
        raise ValueError(f"'{name}' is no name for a connection (letters, digits, '.', '_' and '-')")
    if uri in ("unix", "default") or uri.rstrip("/") == "unix:":
        return Connection(name, "unix", path=default_socket())
    if uri.startswith(("/", "~")):
        return _unix(name, os.path.expanduser(uri))
    try:
        parts = urlsplit(uri)
        scheme = parts.scheme.lower()
        port = parts.port
    except ValueError as problem:
        raise ValueError(f"'{uri}' is no address: {problem}") from None
    if parts.password is not None:
        raise ValueError("a connection holds no password: it is not stored. Use an ssh key and the ssh agent (ssh://USER@HOST/SOCKET)")
    if scheme == "unix":
        if parts.netloc:
            raise ValueError("a unix connection is unix:///path/to/podman.sock (three slashes)")
        return _unix(name, os.path.expanduser(parts.path)) if parts.path else Connection(name, "unix", path=default_socket())
    if scheme == "ssh":
        return _ssh(name, parts, port)
    if scheme in ("tcp", "http"):
        if not parts.hostname or not port or parts.path.strip("/") or parts.query:
            raise ValueError("a tcp connection is tcp://HOST:PORT")
        return Connection(name, "tcp", host=parts.hostname, port=port)
    if scheme == "https":
        raise ValueError("a connection with TLS is not supported: reach the machine by ssh (ssh://USER@HOST/SOCKET)")
    raise ValueError(f"'{uri}' is no connection: unix://SOCKET, ssh://USER@HOST/SOCKET or tcp://HOST:PORT")


def _unix(name: str, path: str) -> Connection:
    if not os.path.isabs(path):
        raise ValueError(f"the socket '{path}' is no absolute path")
    return Connection(name, "unix", path=os.path.normpath(path))


def _ssh(name: str, parts, port: Optional[int]) -> Connection:
    if not parts.hostname:
        raise ValueError("an ssh connection names the machine: ssh://USER@HOST/SOCKET")
    if not parts.path.startswith("/") or parts.path == "/":
        raise ValueError("an ssh connection names the socket on the machine: ssh://USER@HOST/run/user/1000/podman/podman.sock")
    identity = ""
    for option, values in parse_qs(parts.query, keep_blank_values=True).items():
        if _secret_in(option):
            raise ValueError(f"a connection holds no secret ('{option}'): it is not stored. Name the key file with identity=")
        if option != "identity":
            raise ValueError(f"'{option}' is no option of an ssh connection (identity=KEYFILE is the only one)")
        identity = os.path.expanduser(values[-1])
        if not identity:
            raise ValueError("identity= names the file of the key")
    return Connection(name, "ssh", path=parts.path, host=parts.hostname, port=port or 0, user=parts.username or "", identity=identity)


def parse_connections(entries: Iterable[str]) -> Tuple[List[Connection], List[str]]:
    """The connections of the lines of a setting, and a problem for each line that is none (the line is named in it). A name that is
    there twice is the first one: the later line is a problem."""
    found: List[Connection] = []
    problems: List[str] = []
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        try:
            connection = parse_connection(entry)
        except ValueError as problem:
            problems.append(f"{entry.partition('=')[0].strip() or entry}: {problem}")
            continue
        if any(other.name == connection.name for other in found):
            problems.append(f"{connection.name}: there is a connection of this name already")
            continue
        found.append(connection)
    return found, problems


# --------------------------------------------------------------------------------------------------------- the sockets


_TUNNELS: "weakref.WeakSet[SshTunnel]" = weakref.WeakSet()  # the tunnels that are made: none outlives the program


@atexit.register
def _close_tunnels() -> None:
    for tunnel in list(_TUNNELS):
        tunnel.close()


class SshTunnel:
    """The socket of a machine, forwarded to a socket of this one by the ``ssh`` program (``ssh -N -L LOCAL:REMOTE``). It asks nothing:
    ``BatchMode`` makes ssh fail where it would ask for a password or for the trust in a host, and the reason is what ssh said."""

    def __init__(self, connection: Connection, program: str = "ssh", timeout: float = READ_TIMEOUT) -> None:
        self.connection = connection
        self.program = program
        self.timeout = timeout
        self._lock = threading.Lock()
        self._closing = threading.Event()   # set by close(): a tunnel that is being made is given up, and none is made after
        self._process: Optional[subprocess.Popen] = None
        self._folder = ""
        self._errors = ""
        _TUNNELS.add(self)

    @property
    def socket_path(self) -> str:
        return os.path.join(self._folder, "podman.sock") if self._folder else ""

    def command(self, local: str) -> List[str]:
        connection = self.connection
        command = [self.program, "-N", "-T", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                   "-o", f"ConnectTimeout={max(1, int(self.timeout))}", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"]
        if connection.port:
            command += ["-p", str(connection.port)]
        if connection.identity:
            command += ["-i", connection.identity, "-o", "IdentitiesOnly=yes"]
        command += ["-L", f"{local}:{connection.path}", f"{connection.user + '@' if connection.user else ''}{connection.host}"]
        return command

    def ensure(self) -> str:
        """The local socket of the tunnel; the tunnel is made when it is not there (or has ended)."""
        with self._lock:
            if self._closing.is_set():
                raise PodmanError(f"the connection to {self.connection.label} was closed")
            if self._process is not None and self._process.poll() is None:
                return self.socket_path
            self._stop_locked()
            if self.connection.identity and not os.path.isfile(self.connection.identity):
                raise PodmanError(f"the key file {self.connection.identity} is not there")
            self._folder = tempfile.mkdtemp(prefix="ogmkdev-ssh-")
            self._errors = os.path.join(self._folder, "ssh.log")
            local = self.socket_path
            try:
                with open(self._errors, "wb") as log:
                    self._process = subprocess.Popen(self.command(local), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                     stderr=log, start_new_session=True)
            except OSError as problem:
                self._stop_locked()
                raise PodmanError(f"ssh could not be started: {problem}") from None
            deadline = time.monotonic() + self.timeout + 2
            while time.monotonic() < deadline:
                if self._closing.is_set():
                    self._stop_locked()
                    raise PodmanError(f"the connection to {self.connection.label} was closed")
                if self._process.poll() is not None:
                    reason = self._said()
                    self._stop_locked()
                    raise PodmanError(f"ssh to {self.connection.label} failed: {reason or 'it ended without a word'}")
                if os.path.exists(local):
                    return local
                time.sleep(0.03)
            reason = self._said()
            self._stop_locked()
            raise PodmanError(f"ssh to {self.connection.label} did not answer within {self.timeout:g} seconds"
                              + (f": {reason}" if reason else ""))

    def _said(self) -> str:
        """What ssh wrote to its error output: the last lines of it."""
        try:
            with open(self._errors, encoding="utf-8", errors="replace") as handle:
                lines = [line.strip() for line in handle if line.strip()]
        except OSError:
            return ""
        return "; ".join(lines[-3:])

    def said(self) -> str:
        with self._lock:
            return self._said() if self._errors else ""

    def close(self) -> None:
        """Ends ssh and removes the socket; a tunnel that is being made is given up (the call that waits for it fails), and this
        tunnel makes no other."""
        self._closing.set()
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(2)
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = ""


class _Http(http.client.HTTPConnection):
    """An HTTP connection over whatever socket ``opener`` gives."""

    def __init__(self, opener, timeout: float) -> None:
        super().__init__("podman", timeout=timeout)
        self._opener = opener

    def connect(self) -> None:
        self.sock = self._opener(self.timeout)


# ------------------------------------------------------------------------------------------------------------ the client


@dataclass(frozen=True)
class Response:
    status: int
    headers: Dict[str, str]
    body: bytes

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8")) if self.body.strip() else None
        except ValueError:
            raise PodmanError("the answer is no JSON", self.status) from None


class Client:
    """The API of one machine. Its calls raise ``PodmanError`` with a reason a person can act on."""

    def __init__(self, connection: Connection, timeout: float = READ_TIMEOUT, ssh: str = "ssh") -> None:
        self.connection = connection
        self.timeout = timeout
        self.version = ""   # the version of the API, as the service said it
        self._tunnel = SshTunnel(connection, ssh, timeout) if connection.scheme == "ssh" else None

    # ------------------------------------------------------------------------------------------------ the transport

    def _open(self, timeout: float) -> socket.socket:
        connection = self.connection
        if connection.scheme == "tcp":
            return socket.create_connection((connection.host, connection.port), timeout)
        path = self._tunnel.ensure() if self._tunnel is not None else connection.path
        opened = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        opened.settimeout(timeout)
        try:
            opened.connect(path)
        except OSError:
            opened.close()
            raise
        return opened

    def _explain(self, problem: Exception) -> PodmanError:
        """What a failed connection means, said for the connection that was made."""
        connection = self.connection
        where = connection.path if connection.scheme == "unix" else connection.label
        if isinstance(problem, PodmanError):
            return problem
        if isinstance(problem, (socket.timeout, TimeoutError)):
            return PodmanError(f"{where} did not answer in time")
        if isinstance(problem, FileNotFoundError):
            hint = " (is the API service running? systemctl --user enable --now podman.socket)" if connection.scheme == "unix" else ""
            return PodmanError(f"there is no socket at {where}{hint}")
        if isinstance(problem, PermissionError):
            return PodmanError(f"no permission to use the socket {where}")
        if isinstance(problem, ConnectionRefusedError):
            return PodmanError(f"nothing listens at {where}: the connection was refused")
        if isinstance(problem, socket.gaierror):
            return PodmanError(f"the machine {connection.host} is not known")
        if isinstance(problem, (http.client.RemoteDisconnected, http.client.BadStatusLine, ConnectionResetError, BrokenPipeError)):
            said = self._tunnel.said() if self._tunnel is not None else ""
            return PodmanError(f"{where} closed the connection" + (f" ({said})" if said else ""))
        if isinstance(problem, (OSError, http.client.HTTPException)):
            return PodmanError(f"{where}: {problem}")
        return PodmanError(f"{where}: {problem.__class__.__name__}: {problem}")

    def request(self, method: str, path: str, query: Optional[Dict[str, str]] = None, body: Optional[bytes] = None,
                headers: Optional[Dict[str, str]] = None, timeout: Optional[float] = None, accept: Sequence[int] = ()) -> Response:
        """One call. A status of 400 or more raises PodmanError (with the reason the service gave) unless ``accept`` names it."""
        target = path + (("?" + urlencode(query)) if query else "")
        wait = timeout if timeout is not None else self.timeout
        link = _Http(self._open, wait)
        try:
            link.request(method, target, body=body, headers=headers or {})
            answer = link.getresponse()
            data = answer.read(MAX_ANSWER + 1)
            if len(data) > MAX_ANSWER:
                raise PodmanError(f"the answer of {self.connection.name} is longer than {MAX_ANSWER // (1024 * 1024)} MB")
            response = Response(answer.status, {key.lower(): value for key, value in answer.getheaders()}, data)
        except (OSError, http.client.HTTPException) as problem:
            raise self._explain(problem) from None
        finally:
            link.close()
        if response.status >= 400 and response.status not in accept:
            raise PodmanError(_reason(response), response.status)
        return response

    # ------------------------------------------------------------------------------------------------------ the API

    def ping(self) -> str:
        """The version of Podman's API, as the service says it. A service that is no Podman (Docker answers ``/_ping`` too) is refused."""
        answer = self.request("GET", "/libpod/_ping", accept=(404,))
        if answer.status == 404:
            raise PodmanError(f"{self.connection.name} is no Podman API: /libpod/_ping is not there", 404)
        self.version = answer.headers.get("libpod-api-version", "") or DEFAULT_API
        return self.version

    def _api(self, path: str) -> str:
        if not self.version:
            self.ping()
        return f"/v{self.version}/libpod{path}"

    def list(self, kind: str) -> List[Dict[str, Any]]:
        """The pods or the containers of the machine (the ones that are stopped too), as the service lists them."""
        route, query = LISTS[kind]
        found = self.request("GET", self._api(route), query=query).json()
        return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []

    def act(self, kind: str, key: str, action: str) -> str:
        """Starts or stops a container or a pod (``key`` is its name or its id). Returns ``done``, or ``unchanged`` when it was so already.
        A pod is started and stopped with its containers; a container that does not end by itself is killed after ``STOP_GRACE`` seconds."""
        if kind not in ROUTES or action not in ACTIONS:
            raise ValueError(f"a {kind} cannot be {action}ed: pods and containers are started and stopped")
        answer = self.request("POST", self._api(f"{ROUTES[kind]}/{quote(key, safe='')}/{action}"),
                              query=STOP_OPTIONS[kind] if action == "stop" else None, timeout=ACTION_TIMEOUT, accept=(304,))
        if answer.status != 304:
            _check_report(answer)
        return "unchanged" if answer.status == 304 else "done"

    def close(self) -> None:
        if self._tunnel is not None:
            self._tunnel.close()


def _check_report(response: Response) -> None:
    """A call that answers 200 may report what failed in its body: a pod does (``Errs``, a list of what went wrong). What it says is the
    reason; an entry that says nothing (the service writes some errors as ``{}``) is an error all the same."""
    try:
        found = response.json()
    except PodmanError:
        return
    problems: List[str] = []
    for item in found if isinstance(found, list) else [found]:
        if not isinstance(item, dict):
            continue
        for key in ("Err", "Errs"):
            value = item.get(key)
            if isinstance(value, str) and value:
                problems.append(value)
            elif isinstance(value, list):
                problems.extend(each if isinstance(each, str) and each else "the service reported an error" for each in value)
    if problems:
        raise PodmanError("; ".join(problems)[:600], response.status)


def _reason(response: Response) -> str:
    """The reason of a failed call: the message of the service, else the status."""
    try:
        found = json.loads(response.body.decode("utf-8"))
    except ValueError:
        found = None
    if isinstance(found, dict):
        text = str(found.get("message") or found.get("cause") or "").strip()
        if text:
            return text[:600]
    said = response.body.decode("utf-8", "replace").strip()[:200]
    return f"the service answered {response.status}" + (f": {said}" if said else "")

