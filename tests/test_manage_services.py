"""The service manager: services are controlled and fed the same way (status, start, stop, send, recv), without listeners and
without events, and data goes through channels one item at a time."""

import threading
import time
import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.channels import NOTHING
from ogmkdev.manage.services import Services
from ogmkdev.service import Cancelled, Service


def until(check, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.005)
    return check()


class Thing:
    """Something that works on its own and is adopted: it is running between start and stop."""

    def __init__(self):
        self.running = False
        self.starts = []

    def start(self, *args):
        self.starts.append(args)
        self.running = True

    def stop(self):
        self.running = False

    def state(self):
        return "running" if self.running else "stopped"


class Waiter(Service):
    """A job that runs until it is cancelled."""

    label = "Waiting"

    def run(self, cancel, *args):
        self.progress.expect(10)
        self.progress.step()
        if cancel.wait(10):
            raise Cancelled()
        return args


def echo(end, stopping):
    """A stream service: it writes every item it reads back in capitals."""
    while not stopping.is_set():
        item = end.recv(0.02)
        if item is not NOTHING:
            end.send(str(item).upper())


class AdoptedServiceTests(unittest.TestCase):
    def setUp(self):
        self.services = Services()
        self.thing = Thing()
        self.services.adopt("thing", group="Tests", description="a thing", state=self.thing.state,
                            start=self.thing.start, stop=self.thing.stop)

    def test_the_status_says_what_the_service_is_now(self):
        status = self.services.status("thing")
        self.assertEqual(("thing", "adopted", "Tests", "stopped", "a thing"),
                         (status.name, status.kind, status.group, status.state, status.description))
        self.services.start("thing")
        self.assertEqual("running", self.services.status("thing").state)

    def test_start_and_stop_work_the_adopted_thing_and_count_the_runs(self):
        self.assertEqual("started", self.services.start("thing", "--fast"))
        self.assertEqual([("--fast",)], self.thing.starts)
        self.assertEqual(1, self.services.status("thing").runs)
        self.assertEqual("stopped", self.services.stop("thing"))
        self.assertFalse(self.thing.running)

    def test_a_running_service_is_not_started_again_and_a_stopped_one_is_not_stopped(self):
        self.services.start("thing")
        self.assertIsInstance(self.services.start("thing"), Failure)
        self.assertEqual(1, len(self.thing.starts))
        self.services.stop("thing")
        self.assertEqual("not running", self.services.stop("thing"))

    def test_an_unknown_name_is_a_failure_with_the_name(self):
        for call in (self.services.status, self.services.start, self.services.stop, self.services.restart):
            answer = call("nothing")
            self.assertIsInstance(answer, Failure)
            self.assertIn("nothing", answer)

    def test_a_service_that_cannot_be_started_or_stopped_says_so(self):
        self.services.adopt("fixed")
        self.assertIsInstance(self.services.start("fixed"), Failure)
        self.assertIsInstance(self.services.stop("fixed"), Failure)
        self.assertEqual("idle", self.services.status("fixed").state)

    def test_an_error_in_the_thing_is_a_failure_and_stays_in_the_detail(self):
        def broken():
            raise RuntimeError("no disk")

        self.services.adopt("broken", start=broken)
        answer = self.services.start("broken")
        self.assertIsInstance(answer, Failure)
        self.assertIn("no disk", answer)
        self.assertEqual("no disk", self.services.status("broken").detail)

    def test_a_state_function_that_raises_is_a_failed_service(self):
        def state():
            raise OSError("gone")

        self.services.adopt("flaky", state=state)
        self.assertEqual("failed", self.services.status("flaky").state)

    def test_a_name_is_taken_once(self):
        self.assertIsInstance(self.services.adopt("thing"), Failure)

    def test_restart_stops_and_starts_again(self):
        self.services.start("thing")
        self.assertEqual("started", self.services.restart("thing"))
        self.assertEqual(2, len(self.thing.starts))
        self.assertTrue(self.thing.running)

    def test_stop_all_stops_what_runs_and_the_last_added_first(self):
        order = []
        for name in ("a", "b", "c"):
            running = {"on": True}
            self.services.adopt(name, state=lambda r=running: "running" if r["on"] else "stopped",
                                stop=lambda r=running, n=name: (r.update(on=False), order.append(n)))
        self.assertEqual(["c", "b", "a"], self.services.stop_all())
        self.assertEqual(["c", "b", "a"], order)
        self.assertEqual([], self.services.stop_all())

    def test_a_removed_service_is_stopped_and_gone(self):
        self.services.start("thing")
        self.assertTrue(self.services.remove("thing"))
        self.assertFalse(self.thing.running)
        self.assertNotIn("thing", self.services)
        self.assertFalse(self.services.remove("thing"))


class JobServiceTests(unittest.TestCase):
    def setUp(self):
        self.delivered = []
        self.job = Waiter(lambda result, error: self.delivered.append((result, error)))
        self.services = Services()
        self.services.adopt_job("waiter", self.job, group="Jobs", arguments=lambda: ("default",))

    def tearDown(self):
        self.job.shutdown()

    def test_start_makes_a_request_and_the_job_runs(self):
        self.assertEqual("idle", self.services.status("waiter").state)
        self.assertEqual("started", self.services.start("waiter", "x"))
        self.assertTrue(until(lambda: self.services.status("waiter").state == "running"))
        status = self.services.status("waiter")
        self.assertEqual("job", status.kind)
        self.assertEqual("Waiting", status.detail)
        self.assertTrue(until(lambda: self.services.status("waiter").progress == (1, 10)))

    def test_stop_cancels_the_job_and_nothing_is_delivered(self):
        self.services.start("waiter")
        self.assertTrue(until(lambda: self.job.busy))
        self.assertEqual("stopped", self.services.stop("waiter"))
        self.assertTrue(until(lambda: not self.job.busy))
        self.assertEqual("idle", self.services.status("waiter").state)
        self.assertEqual([], self.delivered)

    def test_the_arguments_of_a_start_without_any_come_from_the_function(self):
        done = threading.Event()
        class Quick(Service):
            def run(self, cancel, *args):
                return args

        quick = Quick(lambda result, error: (self.delivered.append(result), done.set()))
        self.services.adopt_job("quick", quick, arguments=lambda: ("from", "function"))
        self.services.start("quick")
        self.assertTrue(done.wait(5))
        self.assertEqual([("from", "function")], self.delivered)
        quick.shutdown()

    def test_restart_cancels_and_starts_the_job_again(self):
        self.services.start("waiter")
        self.assertTrue(until(lambda: self.job.busy))
        self.assertEqual("started", self.services.restart("waiter"))
        self.assertEqual(2, self.services.status("waiter").runs)
        self.assertTrue(until(lambda: self.job.busy))

    def test_a_closed_service_is_stopped(self):
        self.job.shutdown()
        self.assertEqual("stopped", self.services.status("waiter").state)


class OwnedJobTests(unittest.TestCase):
    """A job whose owner makes it when it first needs it, or starts and stops it with more than a request and a cancel."""

    def setUp(self):
        self.services = Services()
        self.made = []   # the job, once the owner has made it
        self.calls = []

    def tearDown(self):
        for job in self.made:
            job.shutdown()

    def make(self):
        job = Waiter(lambda result, error: None)
        self.made.append(job)
        return job

    def adopt(self, **options):
        return self.services.adopt_job("owned", lambda: self.made[0] if self.made else None, group="Owner", **options)

    def test_a_job_that_is_not_made_yet_is_idle_without_detail_and_progress(self):
        self.adopt()
        status = self.services.status("owned")
        self.assertEqual(("idle", "", None, 0), (status.state, status.detail, status.progress, status.runs))

    def test_a_start_without_a_job_is_refused_with_the_name(self):
        self.adopt()
        answer = self.services.start("owned")
        self.assertIsInstance(answer, Failure)
        self.assertIn("owned", answer)
        self.assertEqual(0, self.services.status("owned").runs, "a start that did nothing is no run")

    def test_the_owner_starts_the_job_and_the_service_follows_it(self):
        self.adopt(start=lambda *args: (self.calls.append(args), self.make().request(*args)))
        self.assertEqual("started", self.services.start("owned", "x"))
        self.assertEqual([("x",)], self.calls)
        self.assertTrue(until(lambda: self.services.status("owned").state == "running"))
        self.assertTrue(until(lambda: self.services.status("owned").progress == (1, 10)))
        self.assertEqual("Waiting", self.services.status("owned").detail)

    def test_the_default_stop_cancels_the_job_the_owner_made(self):
        self.adopt(start=lambda *args: self.make().request(*args))
        self.services.start("owned")
        self.assertTrue(until(lambda: self.made[0].busy))
        self.assertEqual("stopped", self.services.stop("owned"))
        self.assertTrue(until(lambda: not self.made[0].busy))

    def test_the_owner_may_stop_the_job_in_its_own_way(self):
        self.adopt(start=lambda *args: self.make().request(*args), stop=lambda: (self.calls.append("stop"),
                                                                                 self.made[0].cancel()))
        self.services.start("owned")
        self.assertTrue(until(lambda: self.made[0].busy))
        self.assertEqual("stopped", self.services.stop("owned"))
        self.assertEqual(["stop"], self.calls)

    def test_a_job_left_to_its_owner_is_shown_but_neither_started_nor_stopped_by_hand(self):
        self.make().request()
        self.adopt(startable=False, stoppable=False)
        self.assertTrue(until(lambda: self.services.status("owned").state == "running"))
        status = self.services.status("owned")
        self.assertEqual((False, False), (status.can_start, status.can_stop))
        self.assertIsInstance(self.services.start("owned"), Failure)
        self.assertIsInstance(self.services.stop("owned"), Failure)
        self.assertEqual([], self.services.stop_all(), "stop all leaves it alone")
        self.assertTrue(self.made[0].busy)


class ByHandTests(unittest.TestCase):
    def test_the_status_says_what_can_be_done_by_hand(self):
        services = Services()
        thing = Thing()
        services.adopt("both", state=thing.state, start=thing.start, stop=thing.stop)
        services.adopt("start-only", start=thing.start)
        services.adopt("stop-only", stop=thing.stop)
        services.adopt("neither")
        services.stream("echo", echo)
        found = {status.name: (status.can_start, status.can_stop) for status in services.status()}
        self.assertEqual({"both": (True, True), "start-only": (True, False), "stop-only": (False, True),
                          "neither": (False, False), "echo": (True, True)}, found)


class StreamServiceTests(unittest.TestCase):
    def setUp(self):
        self.services = Services()
        self.services.stream("echo", echo, group="Streams", description="writes the items back in capitals")

    def tearDown(self):
        self.services.stop_all()

    def test_items_go_in_and_come_out_one_at_a_time(self):
        self.assertEqual("started", self.services.start("echo"))
        self.assertTrue(self.services.send("echo", "one"))
        self.assertTrue(self.services.send("echo", "two"))
        self.assertEqual("ONE", self.services.recv("echo", timeout=5))
        self.assertEqual("TWO", self.services.recv("echo", timeout=5))
        self.assertIs(NOTHING, self.services.recv("echo"))

    def test_many_items_go_in_at_once_and_all_come_out(self):
        self.services.start("echo")
        self.assertEqual(5, self.services.send_all("echo", ["a", "b", "c", "d", "e"]))
        self.assertTrue(until(lambda: self.services.status("echo").waiting_out == 5))
        self.assertEqual(["A", "B", "C", "D", "E"], self.services.recv_all("echo"))
        self.assertEqual([], self.services.recv_all("echo"))

    def test_items_wait_in_the_channel_until_the_service_runs(self):
        self.services.send("echo", "early")
        status = self.services.status("echo")
        self.assertEqual(("idle", 1), (status.state, status.waiting_in))
        self.services.start("echo")
        self.assertEqual("EARLY", self.services.recv("echo", timeout=5))

    def test_the_counters_say_what_went_through(self):
        self.services.start("echo")
        self.services.send_all("echo", ["a", "b"])
        self.assertTrue(until(lambda: self.services.status("echo").waiting_out == 2))
        self.services.recv("echo")
        status = self.services.status("echo")
        self.assertEqual((2, 1, 1), (status.sent, status.received, status.waiting_out))
        stats = self.services.channel_stats("echo")
        self.assertEqual(2, stats["a_to_b"]["pushed"])
        self.assertEqual(1, stats["b_to_a"]["pulled"])

    def test_stop_ends_the_thread_and_the_service_can_start_again(self):
        self.services.start("echo")
        self.assertEqual("running", self.services.status("echo").state)
        self.assertEqual("stopped", self.services.stop("echo"))
        self.assertEqual("stopped", self.services.status("echo").state)
        self.services.start("echo")
        self.services.send("echo", "again")
        self.assertEqual("AGAIN", self.services.recv("echo", timeout=5))
        self.assertEqual(2, self.services.status("echo").runs)

    def test_a_stream_that_raises_is_failed_and_says_why(self):
        def failing(end, stopping):
            raise ValueError("bad token")

        self.services.stream("failing", failing)
        self.services.start("failing")
        self.assertTrue(until(lambda: self.services.status("failing").state == "failed"))
        self.assertEqual("bad token", self.services.status("failing").detail)

    def test_a_stream_that_returns_is_idle(self):
        self.services.stream("short", lambda end, stopping: end.send("done"))
        self.services.start("short")
        self.assertEqual("done", self.services.recv("short", timeout=5))
        self.assertTrue(until(lambda: self.services.status("short").state == "idle"))

    def test_autostart_starts_it_at_once(self):
        self.services.stream("auto", echo, autostart=True)
        self.assertEqual("running", self.services.status("auto").state)

    def test_a_full_channel_that_refuses_says_so(self):
        self.services.stream("small", echo, capacity=2, overflow="refuse")
        self.assertTrue(self.services.send("small", 1))
        self.assertTrue(self.services.send("small", 2))
        self.assertFalse(self.services.send("small", 3))

    def test_a_service_without_a_channel_has_no_data_calls(self):
        self.services.adopt("plain")
        for answer in (self.services.send("plain", 1), self.services.recv("plain"), self.services.recv_all("plain"),
                       self.services.channel_stats("plain"), self.services.send_all("plain", [1])):
            self.assertIsInstance(answer, Failure)


class CtlTests(unittest.TestCase):
    def setUp(self):
        self.services = Services()
        self.thing = Thing()
        self.services.adopt("thing", state=self.thing.state, start=self.thing.start, stop=self.thing.stop,
                            description="a thing")
        self.services.stream("echo", echo, group="Streams")

    def tearDown(self):
        self.services.stop_all()

    def test_list_has_a_line_for_each_service(self):
        lines = self.services.ctl("list").splitlines()
        self.assertEqual(2, len(lines))
        self.assertTrue(lines[0].startswith("thing") and "stopped" in lines[0])
        self.assertTrue(lines[1].startswith("echo") and "idle" in lines[1])

    def test_list_of_nothing_says_so(self):
        self.assertEqual("no services", Services().ctl("list"))

    def test_status_of_one_service(self):
        text = self.services.ctl("status thing")
        self.assertIn("thing (adopted): stopped", text)
        self.assertIn("a thing", text)
        self.assertIn("started 0 time(s)", text)
        self.assertEqual(self.services.ctl("list"), self.services.ctl("status"))

    def test_start_stop_and_restart(self):
        self.assertEqual("thing: started", self.services.ctl("start thing"))
        self.assertTrue(self.thing.running)
        self.assertTrue(self.services.ctl("start thing").startswith("error:"))
        self.assertEqual("thing: started", self.services.ctl("restart thing"))
        self.assertEqual("thing: stopped", self.services.ctl("stop thing"))
        self.assertFalse(self.thing.running)

    def test_arguments_of_start_reach_the_service(self):
        self.services.ctl('start thing --mode "very fast"')
        self.assertEqual([("--mode", "very fast")], self.thing.starts)

    def test_stop_all(self):
        self.services.ctl("start thing")
        self.services.ctl("start echo")
        self.assertEqual("stopped: echo, thing", self.services.ctl("stop all"))
        self.assertEqual("nothing was running", self.services.ctl("stop all"))

    def test_send_and_recv_move_data_through_a_stream(self):
        self.services.ctl("start echo")
        self.assertEqual("sent", self.services.ctl("send echo hello there"))
        self.assertEqual("sent", self.services.ctl("send echo second"))
        self.assertTrue(until(lambda: self.services.status("echo").waiting_out == 2))
        self.assertEqual("HELLO THERE", self.services.ctl("recv echo"))
        self.assertEqual("SECOND", self.services.ctl("recv echo 5"))
        self.assertEqual("nothing waiting", self.services.ctl("recv echo"))

    def test_recv_many_gives_a_line_each(self):
        self.services.ctl("start echo")
        for word in ("a", "b", "c"):
            self.services.ctl(f"send echo {word}")
        self.assertTrue(until(lambda: self.services.status("echo").waiting_out == 3))
        self.assertEqual("A\nB\nC", self.services.ctl("recv echo 10"))

    def test_stats_show_both_directions(self):
        self.services.ctl("start echo")
        self.services.ctl("send echo x")
        self.assertTrue(until(lambda: self.services.status("echo").waiting_out == 1))
        text = self.services.ctl("stats echo")
        self.assertIn("in : pushed 1", text)
        self.assertIn("out: pushed 1", text)

    def test_mistakes_are_answered_with_an_error_line(self):
        for line in ("", "frobnicate", "start", "stop", "restart", "status nothing", "start nothing", "send echo",
                     "send", "recv", "recv echo many", "stats", "stats thing", "recv thing", "start 'open"):
            answer = self.services.ctl(line)
            self.assertTrue(answer.startswith("error:"), f"{line!r}: {answer!r}")

    def test_help_names_the_commands(self):
        text = self.services.ctl("help")
        for command in ("list", "status", "start", "stop", "restart", "send", "recv", "stats"):
            self.assertIn(command, text)


if __name__ == "__main__":
    unittest.main()
