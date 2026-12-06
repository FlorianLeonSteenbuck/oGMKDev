"""The Staging tool without a window (ogmkdev/staging.py): what a machine has is read from the lists of its Podman API, several machines are
asked at once and one that is slow or ill does not hold back the others, a pod or a container is started and stopped (and nothing else is
done to it), the background service does the queued actions first and delivers the machines as they are after them, and the settings keep
the connections without a secret. The machines are fake Podman services (tests/fake_podman.py)."""

import os
import queue
import shutil
import tempfile
import time
import unittest

from ogmkdev import podman, settings
from ogmkdev.podman import Client, parse_connection
from ogmkdev.settings import SettingsStore
from ogmkdev.staging import (READY, UNREACHABLE, UNKNOWN, Machine, Outcome, Report, Staging, StagingService, Thing, arrange, container_of,
                             look, ports_of, span)
from tests.fake_podman import FakePodman, machine_with_things


class SpanAndPortsTests(unittest.TestCase):
    def test_a_length_of_time_in_words(self):
        self.assertEqual(["0 seconds", "1 second", "59 seconds", "1 minute", "3 minutes", "1 hour", "2 hours", "1 day", "5 days"],
                         [span(seconds) for seconds in (0, 1, 59, 60, 200, 3600, 7300, 86400, 5 * 86400 + 3)])
        self.assertEqual("0 seconds", span(-5))

    def test_published_ports_in_words(self):
        port = {"host_ip": "", "container_port": 80, "host_port": 8080, "range": 1, "protocol": "tcp"}
        self.assertEqual("8080→80", ports_of([port]))
        dns = {"container_port": 53, "host_port": 5353, "range": 1, "protocol": "udp"}
        self.assertEqual("8080→80, 5353→53/udp", ports_of([port, dns]))
        self.assertEqual("8080-8089→80-89", ports_of([{**port, "range": 10}]))
        self.assertEqual("80", ports_of([{"container_port": 80, "protocol": "tcp"}]), "a port that is published nowhere is just there")
        for nothing in (None, [], "x", [None], [{"host_port": 1}], [{"container_port": "80"}], [{"container_port": True}]):
            self.assertEqual("", ports_of(nothing), repr(nothing))


class ThingsTests(unittest.TestCase):
    def test_what_can_be_started_and_what_can_be_stopped(self):
        for state, up, start, stop in (("running", True, False, True), ("paused", True, False, True), ("degraded", True, True, True),
                                       ("exited", False, True, False), ("stopped", False, True, False), ("created", False, True, False),
                                       ("configured", False, True, False), ("removing", False, False, False),
                                       ("stopping", False, False, False), ("unknown", False, False, False)):
            thing = Thing("container", "c", state)
            self.assertEqual((up, start, stop), (thing.up, thing.can_start, thing.can_stop), state)

    def test_a_thing_in_a_sentence(self):
        now = 1_800_000_000
        self.assertEqual("container web: running for 2 hours, image nginx:1.27, ports 8080→80",
                         Thing("container", "web", "running", "nginx:1.27", "8080→80", since=now - 7300).describe(now))
        self.assertEqual("container worker: exited with code 1, 3 minutes ago, image tiny:1",
                         Thing("container", "worker", "exited", "tiny:1", exit_code=1, since=now - 200).describe(now))
        self.assertEqual("container job: exited, image tiny:1", Thing("container", "job", "exited", "tiny:1").describe(now))
        members = (Thing("container", "cache", "running", pod="shop"), Thing("container", "db", "exited", pod="shop"))
        self.assertEqual("pod shop: degraded, 1 of 2 containers running", Thing("pod", "shop", "degraded", members=members).describe(now))
        self.assertEqual("container cache: running, pod shop", members[0].describe(now), "no start time is known")


class ArrangeTests(unittest.TestCase):
    def machine(self):
        fake = machine_with_things()
        fake.add_container("Aardvark", state="exited")
        return fake

    def items(self, fake):
        return [dict(pod) for pod in fake.pods.values()], [dict(container) for container in fake.containers.values()]

    def test_pods_hold_their_containers_and_the_others_stand_alone(self):
        pods, containers = arrange(*self.items(self.machine()))
        self.assertEqual(["shop-pod"], [pod.name for pod in pods])
        self.assertEqual(["cache"], [member.name for member in pods[0].members], "the infra container is Podman's own business")
        self.assertEqual("shop-pod", pods[0].members[0].pod)
        self.assertEqual(["Aardvark", "web", "worker"], [thing.name for thing in containers], "sorted without regard to case")
        self.assertEqual(("running", "running"), (pods[0].state, pods[0].members[0].state), "the words of the service are lower case")

    def test_a_container_in_a_pod_that_is_not_listed_stands_alone(self):
        pods, containers = arrange([], [{"Names": ["lost"], "State": "running", "PodName": "gone", "Image": "x"}])
        self.assertEqual((), pods)
        self.assertEqual(["lost"], [thing.name for thing in containers])

    def test_the_fields_of_a_container(self):
        fake = machine_with_things()
        web = container_of(dict(fake.containers["web"]))
        self.assertEqual(("web", "running", "docker.io/library/nginx:1.27", "8080→80", 0), (web.name, web.state, web.image, web.ports,
                                                                                         web.exit_code))
        self.assertAlmostEqual(time.time() - 7200, web.since, delta=30)
        worker = container_of(dict(fake.containers["worker"]))
        self.assertEqual(("exited", 1), (worker.state, worker.exit_code))
        self.assertAlmostEqual(time.time() - 60, worker.since, delta=30, msg="an exited container says when it ended")
        never = container_of({"Names": ["n"], "State": "created", "ExitedAt": -62135596800, "StartedAt": -62135596800})
        self.assertEqual(0.0, never.since)

    def test_what_has_no_name_or_state_is_still_a_row(self):
        thing = container_of({"Id": "abcdef1234567890"})
        self.assertEqual(("abcdef123456", "unknown"), (thing.name, thing.state))
        self.assertFalse(thing.can_start or thing.can_stop)


class LookTests(unittest.TestCase):
    def test_a_machine_that_answers_is_ready_with_what_it_has(self):
        with machine_with_things() as fake:
            connection = parse_connection(f"eu={fake.uri}")
            machine = look(connection, Client(connection, timeout=3))
        self.assertEqual((READY, "4.9.3", ""), (machine.state, machine.version, machine.problem))
        self.assertEqual(["shop-pod"], [pod.name for pod in machine.pods])
        self.assertEqual((2, 3), machine.counts())
        self.assertEqual("Podman 4.9.3, 2 of 3 containers running", machine.summary())
        self.assertEqual("worker", machine.find("container", "worker").name)
        self.assertEqual("cache", machine.find("container", "cache").name, "a container in a pod is found too")
        self.assertIsNone(machine.find("pod", "web"))
        self.assertEqual(["shop-pod", "cache", "web", "worker"], [thing.name for thing in machine.things()])

    def test_a_machine_that_cannot_be_reached_says_why_and_raises_nothing(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(os.rmdir, folder)
        connection = parse_connection(f"eu=unix://{folder}/none.sock")
        machine = look(connection, Client(connection, timeout=1))
        self.assertEqual((UNREACHABLE, ()), (machine.state, machine.pods))
        self.assertIn("there is no socket at", machine.problem)
        self.assertEqual("unreachable", machine.summary())

    def test_a_list_that_fails_makes_the_machine_unreachable_with_the_reason_of_the_service(self):
        with machine_with_things() as fake:
            fake.broken["container"] = 500
            connection = parse_connection(f"eu={fake.uri}")
            machine = look(connection, Client(connection, timeout=3))
        self.assertEqual((UNREACHABLE, "the store is not well"), (machine.state, machine.problem))

    def test_a_machine_that_answers_what_no_podman_does_is_unreachable_too(self):
        class Odd:
            def ping(self):
                return "4.9.3"

            def list(self, kind):
                raise RuntimeError("what is this")

        machine = look(parse_connection("eu=unix"), Odd())
        self.assertEqual((UNREACHABLE, "RuntimeError: what is this"), (machine.state, machine.problem))

    def test_a_machine_that_was_not_asked_is_unknown(self):
        machine = Machine(parse_connection("eu=unix"))
        self.assertEqual((UNKNOWN, "not asked yet", (0, 0)), (machine.state, machine.summary(), machine.counts()))
        self.assertEqual("Podman 4.9.3, no containers", Machine(parse_connection("eu=unix"), READY, "4.9.3").summary())


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.made = []

        def make(connection, **options):
            client = Client(connection, **options)
            self.made.append(client)
            return client

        self.fakes = []
        self.make = make

    def machine(self, name="eu"):
        fake = machine_with_things()
        fake.start()
        self.addCleanup(fake.stop)
        self.fakes.append(fake)
        return parse_connection(f"{name}={fake.uri}")

    def staging(self, *names):
        staging = Staging([self.machine(name) for name in names], timeout=3, make_client=self.make)
        self.addCleanup(staging.close)
        return staging

    def test_all_machines_are_asked_and_keep_the_order_of_the_connections(self):
        staging = self.staging("b-machine", "a-machine", "c-machine")
        self.assertEqual([UNKNOWN] * 3, [machine.state for machine in staging.machines])
        machines = staging.refresh()
        self.assertEqual(["b-machine", "a-machine", "c-machine"], [machine.name for machine in machines])
        self.assertEqual([READY] * 3, [machine.state for machine in machines])
        self.assertEqual(machines, staging.machines)

    def test_a_machine_that_is_slow_does_not_hold_the_others_back(self):
        staging = self.staging("one", "two", "three")
        for fake in self.fakes:
            fake.delay = 0.5
        started = time.monotonic()
        staging.refresh()
        self.assertLess(time.monotonic() - started, 2.0, "three machines at 0.5 seconds a call (3 calls each) do not add up")

    def test_a_machine_that_is_ill_is_one_row_and_the_others_are_well(self):
        staging = self.staging("good", "bad")
        self.fakes[1].hangup = True
        machines = staging.refresh()
        self.assertEqual([READY, UNREACHABLE], [machine.state for machine in machines])
        self.assertIn("closed the connection", machines[1].problem)

    def test_a_machine_is_asked_again_when_it_is_well_again(self):
        staging = self.staging("eu")
        self.fakes[0].hangup = True
        self.assertEqual(UNREACHABLE, staging.refresh()[0].state)
        self.fakes[0].hangup = False
        self.assertEqual(READY, staging.refresh()[0].state)

    def test_no_machines_is_nothing_to_ask(self):
        self.assertEqual((), Staging().refresh())

    def test_starting_and_stopping_say_what_came_of_them(self):
        staging = self.staging("eu")
        self.assertEqual(Outcome("eu", "container", "worker", "start", True, "container worker started on eu"),
                         staging.act("eu", "container", "worker", "start"))
        self.assertEqual("running", self.fakes[0].state_of("worker"))
        self.assertEqual("container worker on eu was running already", staging.act("eu", "container", "worker", "start").text)
        self.assertEqual("container worker stopped on eu", staging.act("eu", "container", "worker", "stop").text)
        self.assertEqual("container worker on eu was stopped already", staging.act("eu", "container", "worker", "stop").text)
        self.assertEqual("pod shop-pod stopped on eu", staging.act("eu", "pod", "shop-pod", "stop").text)
        self.assertEqual("exited", self.fakes[0].state_of("cache"))
        self.assertEqual("pod shop-pod started on eu", staging.act("eu", "pod", "shop-pod", "start").text)
        self.assertEqual("running", self.fakes[0].state_of("cache"))

    def test_what_cannot_be_done_is_a_sentence_with_the_reason(self):
        staging = self.staging("eu")
        self.fakes[0].fails["worker"] = "crun: executable file `busybox` not found"
        failed = staging.act("eu", "container", "worker", "start")
        self.assertFalse(failed.ok)
        self.assertTrue(failed.text.startswith("container worker on eu: unable to start container"), failed.text)
        self.assertIn("executable file `busybox` not found", failed.text)
        missing = staging.act("eu", "container", "nope", "stop")
        self.assertFalse(missing.ok)
        self.assertIn('no container with name or ID "nope" found', missing.text)
        self.assertEqual("there is no machine us", staging.act("us", "container", "web", "stop").text)
        for kind, action in (("container", "remove"), ("pod", "kill"), ("image", "start")):
            refused = staging.act("eu", kind, "web", action)
            self.assertFalse(refused.ok, f"{kind} {action}")
            self.assertIn("pods and containers are started and stopped", refused.text)
        self.assertEqual([], self.fakes[0].asked("DELETE", "/"))
        self.assertEqual("running", self.fakes[0].state_of("web"))

    def test_a_client_stays_while_its_connection_does_and_goes_with_it(self):
        eu, us = self.machine("eu"), self.machine("us")
        staging = Staging([eu, us], timeout=3, make_client=self.make)
        self.addCleanup(staging.close)
        staging.refresh()
        first = {client.connection.name: client for client in self.made}
        self.assertEqual(2, len(self.made))
        staging.refresh()
        self.assertEqual(2, len(self.made), "the same clients were asked again")
        staging.connect([eu])
        self.assertEqual(["eu"], [machine.name for machine in staging.machines], "the machine of a connection that went is gone")
        staging.refresh()
        self.assertEqual(2, len(self.made))
        self.assertIs(first["eu"], self.made[0])
        other = parse_connection(f"eu={self.fakes[1].uri}")
        staging.connect([other])
        self.assertEqual([UNKNOWN], [machine.state for machine in staging.machines], "a connection that changed is not asked yet")
        staging.refresh()
        self.assertEqual(3, len(self.made), "a connection that changed has a new client")

    def test_a_longer_wait_makes_new_clients(self):
        eu = self.machine("eu")
        staging = Staging([eu], timeout=3, make_client=self.make)
        self.addCleanup(staging.close)
        staging.refresh()
        staging.connect([eu], timeout=5)
        staging.refresh()
        self.assertEqual([3, 5], [client.timeout for client in self.made])


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.fake = machine_with_things()
        self.fake.start()
        self.addCleanup(self.fake.stop)
        self.connection = parse_connection(f"eu={self.fake.uri}")
        self.delivered = queue.Queue()
        self.service = StagingService(lambda report, error: self.delivered.put((report, error)), Staging(timeout=3))
        self.addCleanup(self.service.shutdown)

    def next(self):
        return self.delivered.get(timeout=10)

    def test_a_request_delivers_the_machines(self):
        self.service.request([self.connection], 3)
        report, error = self.next()
        self.assertIsNone(error)
        self.assertIsInstance(report, Report)
        self.assertEqual(["eu"], [machine.name for machine in report.machines])
        self.assertEqual((), report.outcomes)

    def test_the_queued_actions_are_done_first_in_their_order_and_the_machines_are_asked_after_them(self):
        self.service.queue("eu", "container", "worker", "start")
        self.service.queue("eu", "container", "web", "stop")
        self.service.queue("eu", "container", "worker", "stop")
        self.assertEqual(3, self.service.pending())
        self.service.request([self.connection], 3)
        report, _error = self.next()
        self.assertEqual(["container worker started on eu", "container web stopped on eu", "container worker stopped on eu"],
                         [outcome.text for outcome in report.outcomes])
        self.assertEqual(0, self.service.pending())
        eu = report.machines[0]
        self.assertEqual(("exited", "exited"), (eu.find("container", "web").state, eu.find("container", "worker").state),
                         "the machines are as they are after the actions")
        calls = [path.rsplit("/", 2)[-2:] for _verb, path in self.fake.requests if "/start" in path or "/stop" in path]
        self.assertEqual([["worker", "start"], ["web", "stop?timeout=10"], ["worker", "stop?timeout=10"]], calls)

    def test_an_action_that_fails_is_an_outcome_and_the_others_go_on(self):
        self.fake.fails["worker"] = "no such binary"
        self.service.queue("eu", "container", "worker", "start")
        self.service.queue("eu", "container", "web", "stop")
        self.service.request([self.connection], 3)
        report, error = self.next()
        self.assertIsNone(error)
        self.assertEqual([False, True], [outcome.ok for outcome in report.outcomes])

    def test_actions_queued_while_it_works_are_done_by_the_run_that_follows(self):
        self.fake.delay = 0.3
        self.service.request([self.connection], 3)
        self.service.queue("eu", "container", "worker", "start")
        self.service.request([self.connection], 3)  # kept for after the run that is going
        first, _ = self.next()
        second, _ = self.next()
        done = [outcome.text for report in (first, second) for outcome in report.outcomes]
        self.assertEqual(["container worker started on eu"], done, "once")
        self.assertEqual("running", self.fake.state_of("worker"))

    def test_cancel_drops_what_was_queued_and_nothing_is_delivered_for_the_run_that_was_cancelled(self):
        self.fake.delay = 0.5
        self.service.request([self.connection], 3)
        self.service.queue("eu", "container", "worker", "start")
        self.service.cancel()
        self.assertEqual(0, self.service.pending())
        with self.assertRaises(queue.Empty):
            self.delivered.get(timeout=2)
        self.assertEqual("exited", self.fake.state_of("worker"))

    def test_shutdown_ends_it_for_good(self):
        self.service.shutdown()
        self.service.queue("eu", "container", "worker", "start")
        self.assertEqual(0, self.service.pending())
        self.service.request([self.connection], 3)
        with self.assertRaises(queue.Empty):
            self.delivered.get(timeout=0.5)

    def test_connections_that_change_between_requests_are_the_machines(self):
        other = FakePodman()
        other.start()
        self.addCleanup(other.stop)
        self.service.request([self.connection], 3)
        self.assertEqual(["eu"], [machine.name for machine in self.next()[0].machines])
        self.service.request([self.connection, parse_connection(f"us={other.uri}")], 3)
        self.assertEqual(["eu", "us"], [machine.name for machine in self.next()[0].machines])
        self.service.request([], 3)
        self.assertEqual((), self.next()[0].machines)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.store = SettingsStore(self.folder, global_path=os.path.join(self.folder, "global", ".editorconfig"))
        self.setting = settings.SETTINGS_BY_KEY[settings.STAGING_KEY]

    def test_the_connections_are_rows_of_a_name_and_an_address_in_the_staging_category(self):
        self.assertEqual(("Staging", "Machines"), self.setting.category)
        self.assertEqual(("connections", "connections", []), (self.setting.kind, settings.ui_of(self.setting),
                                                              settings.default_value(self.setting)))
        self.assertIn("connections", settings.ROW_KINDS)
        self.assertEqual(["eu=unix", "lab=tcp://10.0.0.7:8888"], settings.rows_of(self.setting, "eu=unix; lab=tcp://10.0.0.7:8888"))
        self.assertEqual("eu=unix; lab=tcp://10.0.0.7:8888",
                         settings.text_of_rows(self.setting, ["eu=unix", "", " lab=tcp://10.0.0.7:8888 "]))

    def test_the_other_staging_settings_are_numbers(self):
        for key, default in (("ogmkdev_staging_refresh", 15), ("ogmkdev_staging_timeout", 8)):
            setting = settings.SETTINGS_BY_KEY[key]
            self.assertEqual(("int", default, ("Staging", "Machines")), (setting.kind, settings.default_value(setting), setting.category))

    def test_a_row_that_holds_a_secret_or_is_none_is_not_a_value(self):
        for text, reason in (("eu=ssh://deploy:hunter2@eu.example.com/run/podman/podman.sock", "a connection holds no password"),
                             ("eu=ssh://h/run/podman/podman.sock?password=x", "a connection holds no secret"),
                             ("eu=ssh://h/run/podman/podman.sock?token=x", "a connection holds no secret"),
                             ("eu=https://h:1", "TLS"), ("eu", "NAME=URI"), ("eu=unix; eu=tcp://h:1", "there is a connection of this name"),
                             ("bad name=unix", "no name")):
            result = settings.parse_value(self.setting, text)
            self.assertIsInstance(result, settings.Failure, text)
            self.assertIn(reason, str(result), text)
            self.assertNotIn("hunter2", str(result), "the secret is not repeated")
            self.assertEqual([], settings.typed_value(self.setting, text), "a file with such a row reads as no connections")

    def test_the_machines_of_the_project_come_from_its_editorconfig_over_the_global_ones(self):
        self.store.write("global", self.setting, "a=unix; b=tcp://10.0.0.7:8888")
        self.assertEqual("a=unix; b=tcp://10.0.0.7:8888", self.store.value(settings.STAGING_KEY, os.path.join(self.folder, "_")))
        self.store.write("project", self.setting, "eu=ssh://deploy@eu.example.com/run/podman/podman.sock")
        text = self.store.value(settings.STAGING_KEY, os.path.join(self.folder, "_"))
        found, problems = podman.parse_connections(settings.rows_of(self.setting, text))
        self.assertEqual(([], ["eu"]), (problems, [connection.name for connection in found]))
        with open(os.path.join(self.folder, ".editorconfig"), encoding="utf-8") as handle:
            self.assertIn("ogmkdev_staging_connections = eu=ssh://deploy@eu.example.com/run/podman/podman.sock", handle.read())


if __name__ == "__main__":
    unittest.main()
