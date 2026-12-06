"""The Services tab of the frame: every service of the program in one table, with start, stop, restart and stop all.

The view (``ServicesView``) shows ``Status`` values and keeps its rows, its selection and its buttons right; the frame adopts the
index build, the syntax colours, the watcher of the folders, the Run tab's process, the debug session and each test runner
into ``manage.services``, so the tab, a ``ctl`` line and an extension reach them the same way.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import os
import sys
import unittest

from ogmkdev import runconfig, testing
from ogmkdev.kit import Failure
from ogmkdev.manage.services import Status
from ogmkdev.service import Cancelled, Service
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, window_pixels

if GTK_AVAILABLE:
    from gi.repository import Gtk

    from ogmkdev.frame.services_view import (BAR_HEIGHT, BAR_WIDTH, COL_FILL, COL_TROUGH, STATE_COLOURS, ServicesView)


def status(name, state="idle", **fields):
    values = dict(name=name, kind="job", group="Group", state=state, can_start=True, can_stop=True)
    values.update(fields)
    return Status(**values)


class Waiter(Service):
    """A job that reports three of ten steps and runs until it is cancelled: what an index build looks like halfway."""

    label = "Index"

    def run(self, cancel, *args):
        self.progress.expect(10)
        for _ in range(3):
            self.progress.step()
        if cancel.wait(60):
            raise Cancelled()


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ServicesViewTests(unittest.TestCase):
    def setUp(self):
        self.acts = []
        self.view = ServicesView(lambda action, name: self.acts.append((action, name)))

    def sensitive(self):
        return {action: button.get_sensitive() for action, button in self.view.buttons.items()}

    def test_a_service_is_a_row_with_its_group_kind_state_and_runs(self):
        self.view.show([status("index", "running", group="Analysis", runs=3, detail="Index"),
                        status("run", "idle", kind="process", group="Run")])
        self.assertEqual(["index", "run"], self.view.names())
        self.assertEqual({"group": "Analysis", "kind": "job", "state": "running", "progress": "", "detail": "Index",
                          "runs": "3"}, {key: value for key, value in self.view.row("index").items() if key != "tip"})
        self.assertEqual(("idle", "process"), (self.view.row("run")["state"], self.view.row("run")["kind"]))
        self.assertEqual("2 service(s), 1 running", self.view.summary.get_text())
        with self.assertRaises(KeyError):
            self.view.row("nothing")

    def test_a_failed_service_is_counted_in_the_summary(self):
        self.view.show([status("a", "failed"), status("b", "running"), status("c", "stopped")])
        self.assertEqual("3 service(s), 1 running, 1 failed", self.view.summary.get_text())

    def test_the_rows_change_in_place_and_the_selection_stays(self):
        self.view.show([status("index", "idle"), status("run", "idle")])
        self.view.select("run")
        self.view.show([status("index", "running", detail="reading"), status("run", "running", runs=1)])
        self.assertEqual("run", self.view.selected())
        self.assertEqual(["index", "run"], self.view.names())
        self.assertEqual(("running", "reading", "1"), (self.view.row("index")["state"], self.view.row("index")["detail"],
                                                       self.view.row("run")["runs"]))

    def test_a_new_service_is_a_row_at_the_end_and_a_service_that_is_gone_leaves(self):
        self.view.show([status("a"), status("b"), status("c")])
        self.view.select("b")
        self.view.show([status("a"), status("c"), status("d")])
        self.assertEqual(["a", "c", "d"], self.view.names())
        self.assertIsNone(self.view.selected(), "the selected service is gone, so nothing is selected")
        self.assertEqual({"start": False, "stop": False, "restart": False, "stop-all": False}, self.sensitive())

    def test_a_job_with_progress_shows_its_steps_and_a_job_of_unknown_size_pulses(self):
        self.view.show([status("index", "running", progress=(3, 10)), status("syntax", "running"),
                        status("run", "running", kind="process"), status("idle", "idle")])
        self.assertEqual("3/10", self.view.row("index")["progress"])
        shown = {row[0]: (row[8], row[9], row[6]) for row in self.view.store}  # pulse, bar shown, percent
        self.assertEqual((-1, True, 30), shown["index"])
        self.assertTrue(shown["syntax"][1] and shown["syntax"][0] > 0, "a job of unknown size pulses its bar")
        self.assertFalse(shown["run"][1], "a process has no bar")
        self.assertFalse(shown["idle"][1], "a service that does not run has no bar")

    def test_the_progress_percent_stays_between_zero_and_a_hundred(self):
        self.view.show([status("over", "running", progress=(12, 10)), status("none", "running", progress=(0, 5))])
        percent = {row[0]: row[6] for row in self.view.store}
        self.assertEqual({"over": 100, "none": 0}, percent)

    def test_a_stream_says_what_went_through_its_channel(self):
        self.view.show([status("echo", "running", kind="stream", sent=5, received=3, waiting_in=1, waiting_out=2),
                        status("failing", "failed", kind="stream", detail="bad token")])
        self.assertEqual("in: 5 sent, 1 waiting; out: 3 taken, 2 waiting", self.view.row("echo")["detail"])
        self.assertEqual("bad token", self.view.row("failing")["detail"], "an error is more than the counters")

    def test_the_tooltip_has_the_description_and_the_controls_and_is_safe_markup(self):
        self.view.show([status("a", description="reads <files> & more"),
                        status("b", can_start=False, can_stop=False), status("c", can_stop=False)])
        self.assertEqual("reads &lt;files&gt; &amp; more\njob service, by hand: start, stop", self.view.row("a")["tip"])
        self.assertEqual("job service, no controls: its owner starts and stops it", self.view.row("b")["tip"])
        self.assertIn("by hand: start", self.view.row("c")["tip"])

    def test_the_states_have_their_own_colours_and_a_dark_background_gets_lighter_ones(self):
        self.view.show([status("a", "running"), status("b", "failed")])
        light = {row[0]: row[4] for row in self.view.store}
        self.assertEqual({"a": STATE_COLOURS["light"]["running"], "b": STATE_COLOURS["light"]["failed"]}, light)
        self.view.dark = True
        self.view.show([status("a", "running"), status("b", "failed")])
        dark = {row[0]: row[4] for row in self.view.store}
        self.assertEqual({"a": STATE_COLOURS["dark"]["running"], "b": STATE_COLOURS["dark"]["failed"]}, dark)
        self.assertNotEqual(light, dark)
        self.assertEqual(["failed", "idle", "running", "stopped"], sorted(STATE_COLOURS["light"]))
        self.assertEqual(sorted(STATE_COLOURS["light"]), sorted(STATE_COLOURS["dark"]))

    def test_a_running_service_is_shown_in_bold(self):
        self.view.show([status("a", "running"), status("b", "idle")])
        self.assertEqual({"a": 700, "b": 400}, {row[0]: row[5] for row in self.view.store})

    def test_the_buttons_follow_the_selected_service(self):
        self.view.show([status("idle-one", "idle"), status("running-one", "running"),
                        status("fixed", "running", can_start=False, can_stop=False),
                        status("start-only", "idle", can_stop=False), status("stop-only", "running", can_start=False)])
        self.assertEqual({"start": False, "stop": False, "restart": False, "stop-all": True}, self.sensitive(),
                         "nothing is selected: only stop all, which something can be stopped for")
        expected = {"idle-one": (True, False, True), "running-one": (False, True, True),
                    "fixed": (False, False, False), "start-only": (True, False, False),
                    "stop-only": (False, True, False)}
        for name, (start, stop, restart) in expected.items():
            self.view.select(name)
            self.assertEqual((start, stop, restart), (self.sensitive()["start"], self.sensitive()["stop"],
                                                      self.sensitive()["restart"]), name)

    def test_stop_all_needs_a_service_that_runs_and_can_be_stopped(self):
        self.view.show([status("fixed", "running", can_stop=False), status("idle", "idle")])
        self.assertFalse(self.sensitive()["stop-all"])
        self.view.show([status("fixed", "running", can_stop=False), status("idle", "idle"), status("on", "running")])
        self.assertTrue(self.sensitive()["stop-all"])

    def test_a_click_acts_on_the_selected_service_and_stop_all_on_none(self):
        self.view.show([status("a", "idle"), status("b", "running")])
        self.view.select("a")
        self.view.buttons["start"].emit("clicked")
        self.view.select("b")
        self.view.buttons["stop"].emit("clicked")
        self.view.buttons["restart"].emit("clicked")
        self.view.buttons["stop-all"].emit("clicked")
        self.assertEqual([("start", "a"), ("stop", "b"), ("restart", "b"), ("stop-all", None)], self.acts)

    def test_a_click_without_a_selected_service_does_nothing_but_stop_all(self):
        self.view.show([status("a", "running")])
        for action in ("start", "stop", "restart"):
            self.view.buttons[action].emit("clicked")
        self.assertEqual([], self.acts)

    def shown_in_a_window(self, accent="#7A2EC0", trough="rgba(30,27,38,0.12)"):
        window = Gtk.Window()
        window.set_default_size(900, 240)
        window.set_child(self.view)
        self.addCleanup(window.destroy)
        self.view.look(False, accent, trough)
        window.present()
        return window

    def pixels_of(self, window, colour):
        """Where the exact colour is drawn: (the first column, the last column, how many pixels)."""
        pump_until(lambda: False, timeout=0.5)
        pixels = window_pixels(window)
        found = [x for y in range(60, window.get_height()) for x in range(window.get_width())
                 if pixels[x, y] == colour]
        return (min(found), max(found), len(found)) if found else (None, None, 0)

    def test_the_bar_is_drawn_in_the_accent_of_the_palette_and_not_in_the_blue_of_gtk(self):
        window = self.shown_in_a_window("#7A2EC0")
        self.view.show([status("index", "running", progress=(5, 10))])
        first, last, count = self.pixels_of(window, (0x7A, 0x2E, 0xC0))
        self.assertGreater(count, BAR_HEIGHT * BAR_WIDTH // 4, "half of the bar is the accent")
        self.assertLessEqual(last - first, BAR_WIDTH // 2 + 1, "five steps of ten: half of the trough")
        self.assertEqual(0, self.pixels_of(window, (53, 132, 228))[2], "the default blue of GTK is not used")

    def test_the_bar_follows_the_accent_of_another_scheme(self):
        window = self.shown_in_a_window("#0033B3")
        self.view.show([status("index", "running", progress=(10, 10))])
        first, last, count = self.pixels_of(window, (0x00, 0x33, 0xB3))
        self.assertGreater(last - first, BAR_WIDTH - 4, "ten of ten: the whole trough")
        self.view.look(False, "#CF8E6D", "rgba(30,27,38,0.12)")
        self.view.show([status("index", "running", progress=(10, 10))])
        self.assertGreater(self.pixels_of(window, (0xCF, 0x8E, 0x6D))[2], 100)
        self.assertEqual(0, self.pixels_of(window, (0x00, 0x33, 0xB3))[2])

    def test_a_job_of_unknown_size_is_a_block_that_moves_along_the_trough(self):
        window = self.shown_in_a_window()
        self.view.show([status("syntax", "running")])
        before = self.pixels_of(window, (0x7A, 0x2E, 0xC0))
        for _ in range(4):
            self.view.show([status("syntax", "running")])
        after = self.pixels_of(window, (0x7A, 0x2E, 0xC0))
        self.assertGreater(before[2], 0)
        self.assertLess(before[1] - before[0], BAR_WIDTH // 2, "a block, not the whole bar")
        self.assertNotEqual(before[0], after[0], "it moved")

    def test_the_look_reaches_the_rows_with_the_next_show(self):
        self.view.show([status("a", "running", progress=(1, 2))])
        self.view.look(True, "#B983E0", "rgba(188,190,196,0.12)")
        self.assertNotEqual("#B983E0", self.view.store[0][COL_FILL], "not before the next show")
        self.view.show([status("a", "running", progress=(1, 2))])
        self.assertEqual(("#B983E0", "rgba(188,190,196,0.12)"), (self.view.store[0][COL_FILL], self.view.store[0][COL_TROUGH]))

    def test_no_service_search_box_opens_on_typing(self):
        self.assertFalse(self.view.view.get_enable_search(), "the editor has no find bar, and no table gets one either")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ServicesTabTests(FrameTestCase):
    def replace_index_builder(self, frame):
        """An index build that runs halfway and waits to be stopped, in place of the frame's own."""
        own = getattr(frame, "_index_builder", None)
        if own is not None:
            own.shutdown()
        builder = Waiter(lambda result, error: None)
        self.addCleanup(builder.shutdown)
        frame._index_builder = builder
        return builder

    def write_run_configuration(self, frame, name="service", command="sleep 300"):
        runconfig.save(runconfig.shell_configuration(name, command), runconfig.configuration_path(self.folder, name))
        frame.refresh_run()

    def click(self, frame, action, name=None):
        if name is not None:
            self.assertTrue(frame.services_view.select(name), name)
        frame.services_view.buttons[action].emit("clicked")

    def stop_process_at_the_end(self, frame):
        self.addCleanup(frame.stop_services)

    # ------------------------------------------------------------------------------------------ the tab

    def test_the_tab_is_a_tool_of_the_bottom_panel_and_the_tools_menu_shows_it(self):
        frame = self.frame()
        titles = [frame.bottom.get_tab_label_text(frame.bottom.get_nth_page(index))
                  for index in range(frame.bottom.get_n_pages())]
        self.assertEqual(["Services", "Staging"], titles[-2:], "the Staging tab comes after the Services tab")
        frame.show_services_view()
        self.assertEqual(frame.services_view, frame.bottom.get_nth_page(frame.bottom.get_current_page()))
        entries = [(path, item.label, item.action) for path, item in frame.manage.menus.walk() if item.label == "Show Services"]
        self.assertEqual([(("Tools",), "Show Services", "show-services")], entries)

    def test_the_frame_adopts_its_services_into_the_manager(self):
        frame = self.frame()
        self.assertEqual(["index", "syntax", "watch", "run", "debug", "staging"], frame.manage.services.names())
        groups = {s.name: (s.kind, s.group) for s in frame.manage.services.status()}
        self.assertEqual({"index": ("job", "Analysis"), "syntax": ("job", "Editor"), "watch": ("adopted", "Analysis"),
                          "run": ("process", "Run"), "debug": ("process", "Run"), "staging": ("job", "Staging")}, groups)

    def test_the_tab_lists_what_the_manager_has_and_a_ctl_line_agrees(self):
        frame = self.frame()
        frame.show_services_view()
        self.assertEqual(frame.manage.services.names(), frame.services_view.names())
        for line in frame.manage.services.ctl("list").splitlines():
            self.assertIn(line.split()[0], frame.services_view.names())

    def test_the_services_that_are_not_made_yet_are_idle(self):
        frame = self.frame()
        for name in ("run", "debug"):
            self.assertEqual("idle", frame.manage.services.status(name).state, name)
        self.assertEqual("", frame.manage.services.status("run").detail)

    # ----------------------------------------------------------------------------------------- the index

    def test_the_index_build_is_a_running_job_with_its_steps(self):
        frame = self.frame()
        self.replace_index_builder(frame)
        frame.refresh_index()
        self.assertTrue(pump_until(lambda: frame.manage.services.status("index").progress == (3, 10), timeout=10))
        frame.show_services_view()
        row = frame.services_view.row("index")
        self.assertEqual(("running", "3/10", "Index"), (row["state"], row["progress"], row["detail"]))

    def test_stop_ends_the_index_build_and_the_status_line_says_so(self):
        frame = self.frame()
        builder = self.replace_index_builder(frame)
        frame.refresh_index()
        self.assertTrue(pump_until(lambda: builder.busy, timeout=10))
        frame.show_services_view()
        self.click(frame, "stop", "index")
        self.assertEqual("index build stopped; the index stays as it was", frame.status.get_text())
        self.assertTrue(pump_until(lambda: not builder.busy, timeout=10))
        self.assertTrue(pump_until(lambda: frame.services_view.row("index")["state"] == "idle", timeout=10),
                        "the table is asked again a moment after a click")

    def test_start_builds_the_index_again_and_a_running_build_is_not_started_twice(self):
        frame = self.frame()
        builder = self.replace_index_builder(frame)
        frame.show_services_view()
        self.click(frame, "start", "index")
        self.assertTrue(pump_until(lambda: builder.busy, timeout=10))
        self.assertEqual("refreshing the index in the background", frame.status.get_text())
        frame.refresh_services_view()
        self.assertFalse(frame.services_view.buttons["start"].get_sensitive(), "a build that runs is not started again")
        self.assertIsInstance(frame.manage.services.start("index"), Failure)

    def test_the_syntax_service_is_shown_and_left_to_the_editor(self):
        frame = self.frame()
        frame.show_services_view()
        status_of_syntax = frame.manage.services.status("syntax")
        self.assertEqual((False, False), (status_of_syntax.can_start, status_of_syntax.can_stop))
        self.assertIsInstance(frame.manage.services.start("syntax"), Failure)
        frame.services_view.select("syntax")
        self.assertEqual({"start": False, "stop": False, "restart": False}, {
            key: value for key, value in {a: b.get_sensitive() for a, b in frame.services_view.buttons.items()}.items()
            if key != "stop-all"})

    def test_the_watcher_counts_the_folders_it_watches(self):
        class Monitor:
            def cancel(self):
                pass

        frame = self.frame()
        original = getattr(frame, "_monitors", None)
        self.addCleanup(lambda: setattr(frame, "_monitors", original))
        frame._monitors = {}
        watch = lambda: (frame.manage.services.status("watch").state, frame.manage.services.status("watch").detail)
        self.assertEqual(("idle", ""), watch())
        frame._monitors = {self.folder: Monitor(), os.path.join(self.folder, "lib"): Monitor()}
        self.assertEqual(("running", "2 folder(s) watched"), watch())

    # ------------------------------------------------------------------------------------------- run

    def test_a_run_configuration_is_started_by_name_and_stopped_with_its_process_group(self):
        frame = self.frame()
        self.write_run_configuration(frame)
        self.stop_process_at_the_end(frame)
        self.assertEqual("started", frame.manage.services.start("run", "service"))
        self.assertTrue(frame._service_running())
        running = frame.manage.services.status("run")
        self.assertEqual(("running", 1), (running.state, running.runs))
        self.assertTrue(running.detail.startswith("service: process "), running.detail)
        frame.show_services_view()
        self.assertEqual("running", frame.services_view.row("run")["state"])
        self.click(frame, "stop", "run")
        self.assertFalse(frame._service_running())
        self.assertEqual("process terminated", frame.status.get_text(), "what the Run tab says stays on the status line")
        self.assertTrue(pump_until(lambda: frame.manage.services.status("run").state == "stopped", timeout=10))
        self.assertEqual("service: ended by signal 15", frame.manage.services.status("run").detail)

    def test_a_process_that_ends_with_an_error_is_failed_and_one_that_ends_well_is_idle(self):
        frame = self.frame()
        self.write_run_configuration(frame, "bad", "exit 3")
        self.write_run_configuration(frame, "good", "exit 0")
        self.assertEqual("started", frame.manage.services.start("run", "bad"))
        self.assertTrue(pump_until(lambda: frame.manage.services.status("run").state == "failed", timeout=20))
        self.assertEqual("bad: ended with code 3", frame.manage.services.status("run").detail)
        self.assertEqual("started", frame.manage.services.start("run", "good"))
        self.assertTrue(pump_until(lambda: frame.manage.services.status("run").state == "idle", timeout=20))
        self.assertEqual("good: ended with code 0", frame.manage.services.status("run").detail)

    def test_a_run_that_cannot_start_is_a_failure_with_the_reason(self):
        frame = self.frame()
        answer = frame.manage.services.start("run")
        self.assertIsInstance(answer, Failure)
        self.assertIn("select a run configuration first", answer)
        self.assertEqual(0, frame.manage.services.status("run").runs, "a start that did nothing is no run")
        answer = frame.manage.services.start("run", "nothing")
        self.assertIsInstance(answer, Failure)
        self.assertIn("there is no run configuration 'nothing'", answer)

    def test_a_service_that_runs_is_not_started_again_from_the_tab(self):
        frame = self.frame()
        self.write_run_configuration(frame)
        self.stop_process_at_the_end(frame)
        frame.manage.services.start("run", "service")
        frame.show_services_view()
        frame.services_view.select("run")
        self.assertFalse(frame.services_view.buttons["start"].get_sensitive())
        self.assertTrue(frame.services_view.buttons["stop"].get_sensitive())
        self.assertIsInstance(frame.manage.services.start("run", "service"), Failure)

    def test_restart_ends_the_process_and_runs_it_again(self):
        frame = self.frame()
        self.write_run_configuration(frame)
        self.stop_process_at_the_end(frame)
        frame.manage.services.start("run", "service")
        first = frame._process.pid
        frame.show_services_view()
        self.click(frame, "restart", "run")
        self.assertTrue(frame._service_running())
        self.assertNotEqual(first, frame._process.pid)
        self.assertEqual(2, frame.manage.services.status("run").runs)

    def test_a_debug_session_cannot_be_started_without_a_debug_configuration(self):
        frame = self.frame()
        self.write_run_configuration(frame)
        answer = frame.manage.services.start("debug", "service")
        self.assertIsInstance(answer, Failure)
        self.assertIn("cannot be debugged", answer)
        self.assertEqual("idle", frame.manage.services.status("debug").state)

    def test_a_run_is_refused_while_a_debug_session_runs(self):
        frame = self.frame()
        frame._debugger = object()
        self.addCleanup(lambda: setattr(frame, "_debugger", None))
        frame._debug_name = "session"
        self.assertEqual(("running", "debugging session"), (frame.manage.services.status("debug").state,
                                                            frame.manage.services.status("debug").detail))
        answer = frame.manage.services.start("run")
        self.assertIsInstance(answer, Failure)
        self.assertIn("a debug session runs", answer)

    # ------------------------------------------------------------------------------------------ tests

    def write_tests(self):
        path = os.path.join(self.folder, "tests", "test_calc.py")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("import unittest\n\nclass CalcTest(unittest.TestCase):\n"
                         "    def test_adds(self):\n        self.assertEqual(2, 1 + 1)\n\n"
                         "    def test_divides(self):\n        self.assertEqual(3, 1 + 1)\n")
        return path

    def test_each_unit_test_runner_of_the_folder_is_a_service_once_the_tab_is_shown(self):
        self.write_tests()
        frame = self.frame()
        self.assertNotIn("tests:unittest", frame.manage.services)
        frame.show_services_view()
        self.assertIn("tests:unittest", frame.manage.services)
        row = frame.services_view.row("tests:unittest")
        self.assertEqual(("Tests", "job", "idle"), (row["group"], row["kind"], row["state"]))
        frame.show_services_view()
        self.assertEqual(1, frame.manage.services.names().count("tests:unittest"), "found again, not adopted twice")

    def test_a_test_runner_is_started_from_the_tab_and_its_detail_is_what_its_row_says(self):
        self.write_tests()
        frame = self.frame()
        frame.show_services_view()
        self.click(frame, "start", "tests:unittest")
        self.assertEqual("running unittest", frame.status.get_text(), "what the Tests tab says stays on the status line")
        self.assertTrue(pump_until(lambda: frame.manage.services.status("tests:unittest").detail == "1 pass, 1 fail",
                                   timeout=60))
        self.assertEqual("idle", frame.manage.services.status("tests:unittest").state)
        self.assertEqual("1 pass, 1 fail", frame.tests_store[frame.tests_store.get_iter_first()][1],
                         "the Tests tab says the same")
        self.assertEqual(1, frame.manage.services.status("tests:unittest").runs)

    def test_a_runner_that_runs_can_be_stopped_from_the_tab(self):
        frame = self.frame()
        slow = testing.Runner("slow", self.folder, [sys.executable, "-c", "import time; time.sleep(60)"], "exit")
        frame.show_services_view()  # looks for the runners of the folder: there are none
        frame._adopt_runners([slow])
        frame.refresh_services_view()
        self.click(frame, "start", "tests:slow")
        self.assertTrue(pump_until(lambda: frame.manage.services.status("tests:slow").state == "running", timeout=10))
        self.assertEqual("running...", frame.tests_store[frame._runner_iter(slow)][1])
        self.click(frame, "stop", "tests:slow")
        self.assertTrue(pump_until(lambda: frame.manage.services.status("tests:slow").state == "idle", timeout=20))
        self.assertEqual("slow stopped", frame.status.get_text())

    def test_run_all_makes_the_runners_services_and_a_runner_that_is_gone_leaves(self):
        path = self.write_tests()
        frame = self.frame()
        frame.run_tests()
        self.assertIn("tests:unittest", frame.manage.services)
        frame.stop_tests()
        os.remove(path)
        frame.show_services_view()
        self.assertNotIn("tests:unittest", frame.manage.services)
        self.assertNotIn("tests:unittest", frame.services_view.names())

    def test_a_runner_that_cannot_run_says_why(self):
        frame = self.frame()
        frame._adopt_runners([testing.Runner("ghost", self.folder, [], "exit", "ghost is not installed")])
        self.assertEqual("ghost is not installed", frame.manage.services.status("tests:ghost").detail)

    def test_a_runner_found_again_is_the_one_found_now(self):
        frame = self.frame()
        old = testing.Runner("same", self.folder, [sys.executable, "-c", "pass"], "exit")
        new = testing.Runner("same", self.folder, [sys.executable, "-c", "print(1)"], "exit")
        frame._adopt_runners([old])
        frame._adopt_runners([new])
        self.assertIs(new, frame._runner_units["tests:same"])

    # --------------------------------------------------------------------------------------- stop all

    def test_stop_all_ends_what_runs_and_says_which(self):
        frame = self.frame()
        builder = self.replace_index_builder(frame)
        frame.refresh_index()
        self.write_run_configuration(frame)
        self.stop_process_at_the_end(frame)
        frame.manage.services.start("run", "service")
        self.assertTrue(pump_until(lambda: builder.busy, timeout=10))
        frame.show_services_view()
        self.assertTrue(frame.services_view.buttons["stop-all"].get_sensitive())
        self.click(frame, "stop-all")
        self.assertEqual("stopped: run, index", frame.status.get_text())
        self.assertFalse(frame._service_running())
        self.assertTrue(pump_until(lambda: not builder.busy, timeout=10))

    def test_stop_all_without_a_running_service_says_so(self):
        frame = self.frame()
        frame.show_services_view()
        frame.services_view.buttons["stop-all"].set_sensitive(True)
        self.click(frame, "stop-all")
        self.assertEqual("no service is running", frame.status.get_text())

    def test_a_refused_action_is_on_the_status_line(self):
        frame = self.frame()
        frame.show_services_view()
        self.click(frame, "start", "run")
        self.assertIn("select a run configuration first", frame.status.get_text())

    # --------------------------------------------------------------------------------- the refreshing

    def test_the_tab_refreshes_itself_while_it_is_shown_and_nobody_tells_it(self):
        frame = self.frame()
        self.write_run_configuration(frame)
        self.stop_process_at_the_end(frame)
        frame.show_services_view()
        self.assertEqual("idle", frame.services_view.row("run")["state"])
        frame.manage.services.start("run", "service")  # not through the tab: it must ask the manager by itself
        self.assertTrue(pump_until(lambda: frame.services_view.row("run")["state"] == "running", timeout=10))

    def test_the_tab_does_not_ask_while_another_tool_is_on_top(self):
        frame = self.frame()
        frame.show_services_view()
        frame.show_tool("console")
        before = frame.services_view.row("run")["runs"]
        asked = []
        frame.manage.services.status = lambda *args: asked.append(args) or []
        self.assertTrue(frame._services_tick())
        self.assertEqual([], asked, "a tab nobody sees costs nothing")
        self.assertEqual(before, frame.services_view.row("run")["runs"])

    def test_a_dark_frame_gets_the_dark_state_colours(self):
        frame = self.frame(mode="dark")
        frame.show_services_view()
        colours = {row[0]: row[4] for row in frame.services_view.store}
        self.assertEqual(STATE_COLOURS["dark"]["idle"], colours["run"])

    def test_the_bar_of_the_frame_has_the_accent_of_its_scheme(self):
        from ogmkdev import theme
        frame = self.frame(scheme="classic")
        frame.show_services_view()
        self.assertEqual(theme.palette("light", "classic")["accent"], frame.services_view.accent)
        self.assertEqual("rgba(30,27,38,0.12)", frame.services_view.trough)

    def test_closing_the_frame_ends_the_timer(self):
        frame = self.frame()
        self.assertTrue(frame._services_source)
        frame.close()
        self.assertEqual(0, frame._services_source)


if __name__ == "__main__":
    unittest.main()
