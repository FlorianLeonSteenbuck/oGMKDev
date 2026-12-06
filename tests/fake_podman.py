"""A Podman API service for the tests: it answers on a unix socket (or a tcp port) the way the service of Podman 4.9 does, with the JSON
of a real one (the shapes were taken from ``podman system service``), keeps its pods and containers in memory, and writes down what it
was asked (``requests``). It knows what the staging tool asks: ping, the lists of containers and pods, and start and stop.

It is not a test module (its name has no test_ prefix); ``tests/test_podman.py``, ``tests/test_staging.py`` and the frame tests use it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socketserver
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

ID_LENGTH = 64
NEVER = -62135596800  # the time Podman gives to what has not happened


def make_id(seed: str) -> str:
    return (seed.encode().hex() * ID_LENGTH)[:ID_LENGTH]


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Libpod/4.9.3 (linux)"

    def log_message(self, *args: Any) -> None:  # the tests are quiet
        pass

    def _handle(self) -> None:
        fake: FakePodman = self.server.fake  # type: ignore[attr-defined]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        fake.take(self, self.command, self.path, body)

    do_GET = do_POST = do_DELETE = do_PUT = _handle


class _UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 128

    def handle_error(self, request, client_address) -> None:  # a client that gave up (a timeout of a test) is no news
        pass

    def get_request(self):
        request, _address = super().get_request()
        return request, ("unix", 0)  # BaseHTTPRequestHandler wants an address it can print


class _TcpServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def handle_error(self, request, client_address) -> None:
        pass


class FakePodman:
    """The service. ``with FakePodman() as podman:`` serves on ``podman.socket``; ``FakePodman(tcp=True)`` on ``podman.port`` of
    127.0.0.1."""

    def __init__(self, tcp: bool = False, version: str = "4.9.3", folder: Optional[str] = None) -> None:
        self.version = version
        self.tcp = tcp
        self.requests: List[Tuple[str, str]] = []   # (method, path with its query), the path as it was asked, newest last
        self.delay = 0.0                            # seconds each call takes before it is answered
        self.hangup = False                         # close the connection without an answer
        self.broken: Dict[str, int] = {}            # "container" or "pod" -> the status its list answers with (a machine that is ill)
        self.fails: Dict[str, str] = {}             # the name of a container or pod -> why it cannot be started
        self._lock = threading.Lock()
        self._folder = folder or tempfile.mkdtemp(prefix="fakepodman-")
        self._own_folder = folder is None
        self.socket = os.path.join(self._folder, "podman.sock")
        self.port = 0
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self.containers: Dict[str, Dict[str, Any]] = {}
        self.pods: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------------------------------------ what it holds

    def add_container(self, name: str, image: str = "localhost/tiny:1", state: str = "running", pod: str = "", infra: bool = False,
                      ports: Optional[List[Dict[str, Any]]] = None, command: Tuple[str, ...] = ("busybox", "sleep", "600"),
                      exit_code: int = 0) -> str:
        ident = make_id("c-" + name)
        now = int(time.time())
        stopped = state in ("exited", "stopped")
        self.containers[name] = {
            "AutoRemove": False, "Command": list(command), "Created": "2026-12-06T13:11:54.552243098Z", "CreatedAt": "", "CIDFile": "",
            "Exited": stopped, "ExitedAt": now - 60 if stopped else NEVER, "ExitCode": exit_code, "Id": ident, "Image": image,
            "ImageID": make_id(image), "IsInfra": infra, "Labels": None, "Mounts": [], "Names": [name], "Namespaces": {},
            "Networks": ["podman"], "Pid": 0, "Pod": make_id("p-" + pod) if pod else "", "PodName": pod, "Ports": ports,
            "Restarts": 0, "Size": None, "StartedAt": now - 7200 if state in ("running", "paused") else NEVER, "State": state,
            "Status": ""}
        if pod in self.pods:
            self._sync_pod(pod)
        return ident

    def add_pod(self, name: str, status: str = "Running") -> str:
        """A pod with its infra container (the pod is made first, so the containers of it that follow are in it)."""
        ident = make_id("p-" + name)
        self.pods[name] = {
            "Cgroup": "/libpod_parent", "Containers": [], "Created": "2026-12-06T13:12:32.382263511Z", "Id": ident, "InfraId": "",
            "Name": name, "Namespace": "", "Networks": ["podman"], "Status": status, "Labels": {"app": "shop"}}
        self.pods[name]["InfraId"] = self.add_container(f"{ident[:12]}-infra", state="running" if status == "Running" else "created",
                                                         pod=name, infra=True)
        return ident

    def _sync_pod(self, name: str) -> None:
        self.pods[name]["Containers"] = [{"Id": c["Id"], "Names": c["Names"][0], "Status": c["State"], "RestartCount": 0}
                                          for c in self.containers.values() if c["PodName"] == name]

    def state_of(self, name: str) -> str:
        """The state of a container, or the status of a pod, as the service says it (a pod is told by the case: Running)."""
        return self.containers[name]["State"] if name in self.containers else self.pods[name]["Status"]

    def asked(self, method: str, fragment: str) -> List[str]:
        """The paths (with their queries) of the calls of a method that have the fragment in them."""
        with self._lock:
            return [path for verb, path in self.requests if verb == method and fragment in path]

    # --------------------------------------------------------------------------------------------- serving

    def __enter__(self) -> "FakePodman":
        self.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.stop()

    def start(self) -> None:
        if self.tcp:
            self._server = _TcpServer(("127.0.0.1", 0), _Handler)
            self.port = self._server.server_address[1]
        else:
            self._server = _UnixServer(self.socket, _Handler)
        self._server.fake = self
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._own_folder:
            shutil.rmtree(self._folder, ignore_errors=True)

    @property
    def uri(self) -> str:
        return f"tcp://127.0.0.1:{self.port}" if self.tcp else f"unix://{self.socket}"

    # --------------------------------------------------------------------------------------------- answering

    def take(self, handler: BaseHTTPRequestHandler, method: str, target: str, body: bytes) -> None:
        with self._lock:
            self.requests.append((method, target))
        if self.hangup:
            handler.close_connection = True
            return
        if self.delay:
            time.sleep(self.delay)
        parts = urlsplit(target)
        if parts.path == "/libpod/_ping":
            return self._send(handler, 200, b"OK", {"Libpod-Api-Version": self.version, "Content-Type": "text/plain; charset=utf-8"})
        match = re.match(r"^/v(\d+\.\d+\.\d+)/libpod(/.*)$", parts.path)
        if not match:
            return self._error(handler, 404, "page not found", "no such route")
        self._route(handler, method, unquote(match.group(2)))

    def _route(self, handler: BaseHTTPRequestHandler, method: str, path: str) -> None:
        listing = {"/containers/json": ("container", self.containers), "/pods/json": ("pod", self.pods)}
        if method == "GET" and path in listing:
            kind, things = listing[path]
            if self.broken.get(kind):
                return self._error(handler, self.broken[kind], "the store is not well", "internal error")
            return self._json(handler, 200, [dict(item) for item in things.values()])
        found = re.match(r"^/(containers|pods)/([^/]+)/(start|stop)$", path)
        if method == "POST" and found:
            return self._act(handler, found.group(1)[:-1], found.group(2), found.group(3))
        self._error(handler, 404, "page not found", "no such route")

    def _find(self, kind: str, key: str) -> Optional[str]:
        table = self.containers if kind == "container" else self.pods
        if key in table:
            return key
        for name, item in table.items():
            if item.get("Id") == key:
                return name
        return None

    def _act(self, handler: BaseHTTPRequestHandler, kind: str, key: str, action: str) -> None:
        name = self._find(kind, key)
        if name is None:
            cause = f"no such {kind}"
            return self._error(handler, 404, f'no {kind} with name or ID "{key}" found: {cause}', cause)
        thing = (self.containers if kind == "container" else self.pods)[name]
        field = "State" if kind == "container" else "Status"
        wanted = "running" if action == "start" else "exited"
        if str(thing[field]).lower() == wanted:
            return self._send(handler, 304, b"")
        if action == "start" and name in self.fails:
            if kind == "pod":
                return self._json(handler, 409, {"Errs": [self.fails[name]], "Id": thing["Id"]})
            return self._error(handler, 500, f'unable to start container "{thing["Id"]}": {self.fails[name]}', self.fails[name])
        if kind == "container":
            self._set(thing, wanted)
            if thing["PodName"] in self.pods:
                self._sync_pod(thing["PodName"])
            return self._send(handler, 204, b"")
        thing["Status"] = wanted.capitalize()
        for member in self.containers.values():
            if member["PodName"] == name:
                self._set(member, wanted)
        self._sync_pod(name)
        self._json(handler, 200, {"Errs": None, "Id": thing["Id"]})

    @staticmethod
    def _set(container: Dict[str, Any], state: str) -> None:
        container["State"] = state
        container["Exited"] = state == "exited"
        container["ExitedAt"] = int(time.time()) if state == "exited" else NEVER
        if state == "running":
            container["StartedAt"] = int(time.time())

    # ------------------------------------------------------------------------------------------------ replies

    def _json(self, handler: BaseHTTPRequestHandler, status: int, value: Any) -> None:
        self._send(handler, status, (json.dumps(value) + "\n").encode(), {"Content-Type": "application/json"})

    def _error(self, handler: BaseHTTPRequestHandler, status: int, message: str, cause: str) -> None:
        self._json(handler, status, {"cause": cause, "message": message, "response": status})

    def _send(self, handler: BaseHTTPRequestHandler, status: int, body: bytes, headers: Optional[Dict[str, str]] = None) -> None:
        handler.send_response(status)
        handler.send_header("Libpod-Api-Version", self.version)
        for name, value in (headers or {}).items():
            handler.send_header(name, value)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        if body:
            handler.wfile.write(body)


def machine_with_things() -> FakePodman:
    """A service with a bit of everything, as the tests of the staging tool want it: ``web`` runs (port 8080 to 80), ``worker`` has exited
    with code 1, and the pod ``shop-pod`` runs with its infra container and ``cache``."""
    fake = FakePodman()
    fake.add_container("web", image="docker.io/library/nginx:1.27", state="running",
                       ports=[{"host_ip": "", "container_port": 80, "host_port": 8080, "range": 1, "protocol": "tcp"}])
    fake.add_container("worker", image="localhost/tiny:1", state="exited", exit_code=1)
    fake.add_pod("shop-pod")
    fake.add_container("cache", image="localhost/tiny:1", state="running", pod="shop-pod")
    return fake
