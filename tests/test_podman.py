"""The Podman client and the connections: the lines of ``ogmkdev_staging_connections`` are read (and what holds a secret is refused),
the client lists the pods and containers of a machine and starts and stops them over a unix socket, a tcp port and an ssh tunnel (a
stand-in for ``ssh`` that links the sockets), and what goes wrong with a machine is said in words. The service is a fake one
(``tests/fake_podman.py``) that answers with what a real Podman 4.9 answers."""

import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from unittest import mock

from ogmkdev import podman
from ogmkdev.podman import Client, PodmanError, parse_connection, parse_connections
from tests.fake_podman import FakePodman, machine_with_things


class ConnectionLineTests(unittest.TestCase):
    def test_a_unix_socket_by_its_path_or_its_address(self):
        for line in ("a=/run/podman/podman.sock", "a=unix:///run/podman/podman.sock", "a=unix:/run/podman/podman.sock"):
            connection = parse_connection(line)
            self.assertEqual(("a", "unix", "/run/podman/podman.sock"), (connection.name, connection.scheme, connection.path), line)
        self.assertEqual("unix:///run/podman/podman.sock", parse_connection("a=/run/podman/podman.sock").uri)
        self.assertEqual("/run/podman/podman.sock", parse_connection("a=/run/podman/podman.sock").label)

    def test_a_home_folder_in_a_path_is_the_home_of_the_user(self):
        with mock.patch.dict(os.environ, {"HOME": "/home/ana"}):
            self.assertEqual("/home/ana/p.sock", parse_connection("a=~/p.sock").path)

    def test_unix_alone_is_the_socket_of_the_user(self):
        with mock.patch("os.geteuid", return_value=1000), mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/run/user/1000"}):
            for line in ("local=unix", "local=default", "local=unix://", "local=unix:"):
                self.assertEqual("/run/user/1000/podman/podman.sock", parse_connection(line).path, line)
        with mock.patch("os.geteuid", return_value=0):
            self.assertEqual("/run/podman/podman.sock", parse_connection("local=unix").path)
        with mock.patch("os.geteuid", return_value=1234), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual("/run/user/1234/podman/podman.sock", parse_connection("local=unix").path)

    def test_an_ssh_connection_names_the_user_the_machine_the_port_the_socket_and_the_key(self):
        with mock.patch.dict(os.environ, {"HOME": "/home/ana"}):
            connection = parse_connection("eu=ssh://deploy@eu.example.com:2222/run/user/1000/podman/podman.sock?identity=~/.ssh/stage")
        self.assertEqual(("ssh", "deploy", "eu.example.com", 2222, "/run/user/1000/podman/podman.sock", "/home/ana/.ssh/stage"),
                         (connection.scheme, connection.user, connection.host, connection.port, connection.path, connection.identity))
        self.assertEqual("deploy@eu.example.com:2222", connection.label)
        self.assertEqual("ssh://deploy@eu.example.com:2222/run/user/1000/podman/podman.sock?identity=/home/ana/.ssh/stage", connection.uri)
        plain = parse_connection("eu=ssh://eu.example.com/run/podman/podman.sock")
        self.assertEqual(("", 0, ""), (plain.user, plain.port, plain.identity))
        self.assertEqual("eu.example.com", plain.label)

    def test_a_tcp_connection_names_the_machine_and_the_port_and_is_not_encrypted(self):
        connection = parse_connection("lab=tcp://10.0.0.7:8888")
        self.assertEqual(("tcp", "10.0.0.7", 8888, "10.0.0.7:8888", False), (connection.scheme, connection.host, connection.port,
                                                                           connection.label, connection.encrypted))
        self.assertEqual("tcp://10.0.0.7:8888", connection.uri)
        self.assertEqual("tcp", parse_connection("lab=http://10.0.0.7:8888").scheme)
        self.assertEqual("::1", parse_connection("lab=tcp://[::1]:8888").host)
        self.assertTrue(parse_connection("a=/run/podman/podman.sock").encrypted)
        self.assertTrue(parse_connection("eu=ssh://h/run/podman/podman.sock").encrypted)

    def refused(self, line):
        with self.assertRaises(ValueError) as caught:
            parse_connection(line)
        return str(caught.exception)

    def test_a_password_is_never_taken_in(self):
        for line in ("eu=ssh://deploy:hunter2@eu.example.com/run/podman/podman.sock", "lab=tcp://root:pw@10.0.0.7:8888",
                     "eu=ssh://deploy:@eu.example.com/run/podman/podman.sock", "a=unix://user:pw@/run/podman/podman.sock"):
            self.assertIn("no password", self.refused(line), line)
            self.assertNotIn("hunter2", self.refused(line), "the secret is not repeated")
        for option in ("password", "passwd", "token", "secret", "key", "pass"):
            self.assertIn("no secret", self.refused(f"eu=ssh://h/run/podman/podman.sock?{option}=abc"), option)

    def test_what_is_no_connection_is_refused_with_its_reason(self):
        self.assertIn("NAME=URI", self.refused("just-a-text"))
        self.assertIn("NAME=URI", self.refused("=unix"))
        self.assertIn("NAME=URI", self.refused("a="))
        self.assertIn("no name", self.refused("bad name=unix"))
        self.assertIn("no name", self.refused("-a=unix"))
        self.assertIn("absolute", self.refused("a=unix:relative/podman.sock"))
        self.assertIn("three slashes", self.refused("a=unix://host/run/podman.sock"))
        self.assertIn("names the socket", self.refused("eu=ssh://deploy@eu.example.com"))
        self.assertIn("names the socket", self.refused("eu=ssh://deploy@eu.example.com/"))
        self.assertIn("names the machine", self.refused("eu=ssh:///run/podman/podman.sock"))
        self.assertIn("identity=KEYFILE", self.refused("eu=ssh://h/run/podman/podman.sock?compression=yes"))
        self.assertIn("names the file", self.refused("eu=ssh://h/run/podman/podman.sock?identity="))
        self.assertIn("tcp://HOST:PORT", self.refused("lab=tcp://10.0.0.7"))
        self.assertIn("tcp://HOST:PORT", self.refused("lab=tcp://10.0.0.7:8888/path"))
        self.assertIn("TLS", self.refused("lab=https://10.0.0.7:8888"))
        self.assertIn("unix://SOCKET", self.refused("lab=ftp://10.0.0.7"))
        self.assertIn("unix://SOCKET", self.refused("lab=somewhere"))
        self.assertIn("no address", self.refused("lab=tcp://10.0.0.7:notaport"))

    def test_the_lines_of_a_setting_become_connections_and_the_problems_of_the_others(self):
        found, problems = parse_connections([
            "local=unix", "", "  ", "eu=ssh://deploy@eu.example.com/run/podman/podman.sock", "oops", "eu=tcp://1.2.3.4:5",
            "bad=ssh://u:pw@h/run/podman/podman.sock"])
        self.assertEqual(["local", "eu"], [connection.name for connection in found])
        self.assertEqual("ssh", found[1].scheme, "the first of two with a name is the one")
        self.assertEqual(3, len(problems))
        self.assertTrue(problems[0].startswith("oops"))
        self.assertTrue(problems[1].startswith("eu: there is a connection of this name already"))
        self.assertTrue(problems[2].startswith("bad: ") and "no password" in problems[2])


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.fake = machine_with_things()
        self.fake.start()
        self.addCleanup(self.fake.stop)
        self.client = Client(parse_connection(f"m={self.fake.uri}"), timeout=3)
        self.addCleanup(self.client.close)

    def names(self, kind):
        return sorted(item["Name"] if kind == "pod" else item["Names"][0] for item in self.client.list(kind))

    def test_ping_says_the_version_of_the_api_and_the_calls_use_it(self):
        self.assertEqual("4.9.3", self.client.ping())
        self.client.list("pod")
        self.assertIn("/v4.9.3/libpod/pods/json", [path for _verb, path in self.fake.requests])

    def test_an_older_service_is_asked_in_its_own_version(self):
        self.fake.version = "3.4.4"
        self.client.list("pod")
        self.assertIn("/v3.4.4/libpod/pods/json", [path for _verb, path in self.fake.requests])

    def test_the_pods_and_the_containers_of_the_machine_are_listed(self):
        self.assertEqual(["shop-pod"], self.names("pod"))
        self.assertEqual(["cache", "web", "worker"], [name for name in self.names("container") if "infra" not in name])
        self.assertIn("/v4.9.3/libpod/containers/json?all=true", [path for _verb, path in self.fake.requests],
                      "the containers that are stopped are listed too")
        self.assertEqual(["Running"], [pod["Status"] for pod in self.client.list("pod")])

    def test_start_and_stop_say_when_there_was_nothing_to_do(self):
        self.assertEqual("done", self.client.act("container", "worker", "start"))
        self.assertEqual("running", self.fake.state_of("worker"))
        self.assertEqual("unchanged", self.client.act("container", "worker", "start"))
        self.assertEqual("done", self.client.act("container", "worker", "stop"))
        self.assertEqual("exited", self.fake.state_of("worker"))
        self.assertEqual("unchanged", self.client.act("container", "worker", "stop"))
        self.assertEqual(["/v4.9.3/libpod/containers/worker/stop?timeout=10", "/v4.9.3/libpod/containers/worker/stop?timeout=10"],
                         self.fake.asked("POST", "/stop"), "a container is given its time before it is killed")
        self.assertEqual(["/v4.9.3/libpod/containers/worker/start", "/v4.9.3/libpod/containers/worker/start"],
                         self.fake.asked("POST", "/start"))

    def test_a_pod_is_stopped_and_started_as_a_whole(self):
        self.assertEqual("done", self.client.act("pod", "shop-pod", "stop"))
        self.assertEqual("exited", self.fake.state_of("cache"))
        self.assertEqual("Exited", self.fake.state_of("shop-pod"))
        self.assertEqual("done", self.client.act("pod", "shop-pod", "start"))
        self.assertEqual("running", self.fake.state_of("cache"))
        self.assertEqual("unchanged", self.client.act("pod", "shop-pod", "start"))
        self.assertEqual(["/v4.9.3/libpod/pods/shop-pod/stop?t=10"], self.fake.asked("POST", "pods/shop-pod/stop"))

    def test_a_thing_is_named_by_its_id_as_well(self):
        ident = next(item["Id"] for item in self.client.list("container") if item["Names"][0] == "web")
        self.assertEqual("done", self.client.act("container", ident, "stop"))
        self.assertEqual("exited", self.fake.state_of("web"))

    def test_nothing_but_starting_and_stopping_is_asked_of_a_machine(self):
        for kind, action in (("container", "remove"), ("container", "kill"), ("container", "pause"), ("pod", "remove"),
                             ("image", "start"), ("volume", "stop"), ("network", "remove")):
            with self.assertRaises(ValueError, msg=f"{kind} {action}"):
                self.client.act(kind, "web", action)
        self.assertEqual([], self.fake.asked("POST", "/"), "no call was made")
        self.assertEqual([], self.fake.asked("DELETE", "/"))

    def test_a_container_that_cannot_start_says_why(self):
        self.fake.fails["worker"] = "crun: executable file `busybox` not found in $PATH: No such file or directory"
        with self.assertRaises(PodmanError) as caught:
            self.client.act("container", "worker", "start")
        self.assertEqual(500, caught.exception.status)
        self.assertIn("executable file `busybox` not found", str(caught.exception))
        self.assertEqual("exited", self.fake.state_of("worker"))

    def test_a_pod_that_cannot_start_says_why(self):
        self.client.act("pod", "shop-pod", "stop")
        self.fake.fails["shop-pod"] = "container cache: port 8080 is already allocated"
        with self.assertRaises(PodmanError) as caught:
            self.client.act("pod", "shop-pod", "start")
        self.assertEqual(409, caught.exception.status)
        self.assertEqual("the service answered 409: " + json.dumps(
            {"Errs": ["container cache: port 8080 is already allocated"], "Id": self.fake.pods["shop-pod"]["Id"]}), str(caught.exception))

    def test_what_is_not_there_is_a_reason_not_a_crash(self):
        for kind in ("container", "pod"):
            with self.assertRaises(PodmanError) as caught:
                self.client.act(kind, "nope", "start")
            self.assertEqual(404, caught.exception.status)
            self.assertIn(f'no {kind} with name or ID "nope" found', str(caught.exception))

    def test_the_report_of_an_action_that_failed_is_the_reason_even_when_the_status_is_200(self):
        for report, wanted in (({"Errs": ["container c1: cannot stop: busy"], "Id": "p"}, "container c1: cannot stop: busy"),
                               ({"Errs": [{}], "Id": "p"}, "the service reported an error"),
                               ({"Err": "no such thing"}, "no such thing"), ([{"Err": "one"}, {"Err": "two"}], "one; two")):
            with mock.patch.object(Client, "request", return_value=podman.Response(200, {}, json.dumps(report).encode())):
                with self.assertRaises(PodmanError) as caught:
                    self.client.act("pod", "shop-pod", "stop")
            self.assertEqual(wanted, str(caught.exception))
        with mock.patch.object(Client, "request", return_value=podman.Response(200, {}, json.dumps({"Errs": None, "Id": "p"}).encode())):
            self.assertEqual("done", self.client.act("pod", "shop-pod", "stop"))

    def test_a_list_that_fails_says_the_reason_of_the_service(self):
        self.fake.broken["pod"] = 500
        with self.assertRaises(PodmanError) as caught:
            self.client.list("pod")
        self.assertEqual((500, "the store is not well"), (caught.exception.status, str(caught.exception)))
        self.assertEqual(3 + 1, len(self.client.list("container")), "the other list is well")

    def test_calls_from_several_threads_are_answered_each(self):
        found, problems = [], []

        def ask():
            try:
                found.append(len(self.client.list("container")))
            except Exception as problem:
                problems.append(problem)

        threads = [threading.Thread(target=ask) for _ in range(24)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual([], problems)
        self.assertEqual([len(self.fake.containers)] * 24, found)


class TroubleTests(unittest.TestCase):
    def test_a_socket_that_is_not_there_says_how_it_is_started(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: os.rmdir(folder))
        client = Client(parse_connection(f"m=unix://{folder}/none.sock"), timeout=2)
        with self.assertRaises(PodmanError) as caught:
            client.ping()
        self.assertIn(f"there is no socket at {folder}/none.sock", str(caught.exception))
        self.assertIn("podman.socket", str(caught.exception))

    def test_a_port_nobody_listens_at_is_refused_in_words(self):
        with FakePodman(tcp=True) as fake:
            port = fake.port
        client = Client(parse_connection(f"m=tcp://127.0.0.1:{port}"), timeout=2)
        with self.assertRaises(PodmanError) as caught:
            client.ping()
        self.assertIn(f"nothing listens at 127.0.0.1:{port}", str(caught.exception))

    def test_a_machine_that_is_slow_does_not_hold_the_caller_for_ever(self):
        with FakePodman() as fake:
            fake.delay = 1.0
            client = Client(parse_connection(f"m={fake.uri}"), timeout=0.2)
            with self.assertRaises(PodmanError) as caught:
                client.ping()
        self.assertIn("did not answer in time", str(caught.exception))

    def test_a_machine_that_closes_the_connection_is_said_to(self):
        with FakePodman() as fake:
            fake.hangup = True
            with self.assertRaises(PodmanError) as caught:
                Client(parse_connection(f"m={fake.uri}"), timeout=2).ping()
        self.assertIn("closed the connection", str(caught.exception))

    def test_a_socket_of_something_that_is_no_podman_is_refused(self):
        with FakePodman() as fake:
            fake.version = "4.9.3"
            original = fake.take

            def docker(handler, method, target, body):
                if target == "/libpod/_ping":
                    return fake._error(handler, 404, "page not found", "no such route")
                return original(handler, method, target, body)

            fake.take = docker
            with self.assertRaises(PodmanError) as caught:
                Client(parse_connection(f"m={fake.uri}"), timeout=2).ping()
        self.assertIn("is no Podman API", str(caught.exception))

    def test_an_answer_that_is_no_json_is_said_so(self):
        with self.assertRaises(PodmanError) as caught:
            podman.Response(200, {}, b"<html>").json()
        self.assertIn("no JSON", str(caught.exception))
        self.assertIsNone(podman.Response(204, {}, b"").json())

    def test_an_error_without_a_message_is_the_status(self):
        with FakePodman() as fake:
            original = fake.take

            def sick(handler, method, target, body):
                if "/containers/json" in target:
                    return fake._send(handler, 503, b"")
                return original(handler, method, target, body)

            fake.take = sick
            with self.assertRaises(PodmanError) as caught:
                Client(parse_connection(f"m={fake.uri}"), timeout=2).list("container")
        self.assertEqual(503, caught.exception.status)
        self.assertIn("the service answered 503", str(caught.exception))


FAKE_SSH = '''#!{python}
"""A stand-in for ssh: it writes down how it was called, and then does what the mode says. -L LOCAL:REMOTE makes LOCAL a link to the
socket REMOTE (so the client talks to it as it would through a tunnel) and stays until it is ended."""
import os, socket, sys, time
log, mode = os.environ["FAKE_SSH_LOG"], os.environ.get("FAKE_SSH_MODE", "link")
with open(log, "a") as handle:
    handle.write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
local, remote = args[args.index("-L") + 1].split(":", 1)
if mode == "fail":
    sys.stderr.write("Permission denied (publickey).\\n")
    sys.exit(255)
if mode == "silent-death":
    sys.exit(1)
if mode == "never":
    time.sleep(60)
if mode == "hangup":
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(local)
    listener.listen(5)
    sys.stderr.write("channel 2: open failed: connect failed: No such file or directory\\n")
    sys.stderr.flush()
    while True:
        connection, _ = listener.accept()
        connection.close()
os.symlink(remote, local)
time.sleep(3600)
'''


class SshTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fakessh-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))
        self.program = os.path.join(self.folder, "ssh")
        with open(self.program, "w", encoding="utf-8") as handle:
            handle.write(FAKE_SSH.replace("{python}", sys.executable))
        os.chmod(self.program, os.stat(self.program).st_mode | stat.S_IXUSR)
        self.log = os.path.join(self.folder, "calls.log")
        patch = mock.patch.dict(os.environ, {"FAKE_SSH_LOG": self.log})
        patch.start()
        self.addCleanup(patch.stop)
        self.fake = machine_with_things()
        self.fake.start()
        self.addCleanup(self.fake.stop)

    def client(self, extra="", timeout=4):
        connection = parse_connection(f"eu=ssh://deploy@eu.example.com:2222{self.fake.socket}{extra}")
        client = Client(connection, timeout=timeout, ssh=self.program)
        self.addCleanup(client.close)
        return client

    def calls(self):
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_the_tunnel_is_made_by_ssh_without_a_question_and_the_api_is_spoken_through_it(self):
        client = self.client()
        self.assertEqual("4.9.3", client.ping())
        self.assertEqual(len(machine_with_things().containers), len(client.list("container")))
        self.assertEqual(1, len(self.calls()), "one tunnel serves the calls that follow")
        arguments = self.calls()[0].split()
        for wanted in ("-N", "-T", "BatchMode=yes", "ExitOnForwardFailure=yes", "ConnectTimeout=4", "-p", "2222", "deploy@eu.example.com"):
            self.assertIn(wanted, arguments)
        self.assertEqual(f"{arguments[arguments.index('-L') + 1].split(':')[1]}", self.fake.socket)
        self.assertNotIn("-i", arguments, "no key file was named")

    def test_the_key_file_is_named_by_its_path_and_only_that_key_is_used(self):
        key = os.path.join(self.folder, "stage_key")
        open(key, "w").close()
        client = self.client(f"?identity={key}")
        client.ping()
        arguments = self.calls()[0].split()
        self.assertEqual(key, arguments[arguments.index("-i") + 1])
        self.assertIn("IdentitiesOnly=yes", arguments)

    def test_a_key_file_that_is_not_there_is_said_before_ssh_is_started(self):
        client = self.client(f"?identity={self.folder}/missing_key")
        with self.assertRaises(PodmanError) as caught:
            client.ping()
        self.assertIn("missing_key is not there", str(caught.exception))
        self.assertFalse(os.path.exists(self.log), "ssh was not started")

    def test_what_ssh_says_when_it_cannot_log_in_is_the_reason(self):
        with mock.patch.dict(os.environ, {"FAKE_SSH_MODE": "fail"}):
            with self.assertRaises(PodmanError) as caught:
                self.client().ping()
        self.assertIn("ssh to deploy@eu.example.com:2222 failed: Permission denied (publickey).", str(caught.exception))

    def test_an_ssh_that_ends_without_a_word_is_said_to(self):
        with mock.patch.dict(os.environ, {"FAKE_SSH_MODE": "silent-death"}):
            with self.assertRaises(PodmanError) as caught:
                self.client().ping()
        self.assertIn("ended without a word", str(caught.exception))

    def test_an_ssh_that_makes_no_tunnel_in_time_is_ended(self):
        with mock.patch.dict(os.environ, {"FAKE_SSH_MODE": "never"}):
            client = self.client(timeout=0.3)
            started = __import__("time").monotonic()
            with self.assertRaises(PodmanError) as caught:
                client.ping()
        self.assertIn("did not answer within 0.3 seconds", str(caught.exception))
        self.assertLess(__import__("time").monotonic() - started, 10)

    def test_a_socket_that_is_not_on_the_machine_is_ssh_s_word_for_it(self):
        with mock.patch.dict(os.environ, {"FAKE_SSH_MODE": "hangup"}):
            with self.assertRaises(PodmanError) as caught:
                self.client().ping()
        self.assertIn("closed the connection", str(caught.exception))
        self.assertIn("connect failed: No such file or directory", str(caught.exception))

    def test_a_missing_ssh_program_is_said(self):
        connection = parse_connection("eu=ssh://h/run/podman/podman.sock")
        with self.assertRaises(PodmanError) as caught:
            Client(connection, ssh="/nonexistent/ssh").ping()
        self.assertIn("ssh could not be started", str(caught.exception))

    def test_closing_the_client_ends_ssh_and_removes_the_socket(self):
        client = self.client()
        client.ping()
        tunnel = client._tunnel
        local, process = tunnel.socket_path, tunnel._process
        self.assertTrue(os.path.lexists(local))
        client.close()
        self.assertFalse(os.path.lexists(local))
        self.assertIsNotNone(process.poll(), "ssh has ended")

    def test_a_tunnel_that_ended_is_made_again(self):
        client = self.client()
        client.ping()
        client._tunnel._process.terminate()
        client._tunnel._process.wait(5)
        self.assertEqual("4.9.3", client.ping())
        self.assertEqual(2, len(self.calls()))


class SettingLinesTests(unittest.TestCase):
    def test_none_of_the_forms_keeps_a_secret_in_the_connection_that_is_read_back(self):
        found, problems = parse_connections(["a=ssh://u@h/run/podman/podman.sock?identity=/k", "b=tcp://h:1", "c=unix"])
        self.assertEqual([], problems)
        for connection in found:
            for text in (connection.uri, connection.label):
                self.assertNotIn("password", text.lower())


if __name__ == "__main__":
    unittest.main()
