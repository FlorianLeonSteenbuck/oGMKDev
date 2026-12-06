"""The Staging tab of the frame: the machines of the project (Podman sockets) as rows of the explorer's tree element, without folders,
and starting and stopping what runs on them, nothing else.

The machines here are fake Podman services (``tests/fake_podman.py``) that answer on a unix socket the way the service of Podman 4.9
does; a machine that does not answer is a tcp port nobody listens on. The settings are the project's ``.editorconfig`` (the
connections, written the way the settings dialog writes them).

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import time
import unittest

from ogmkdev.kit import Failure
from ogmkdev.settings import STAGING_KEY, SettingsStore
from tests.fake_podman import machine_with_things
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until

if GTK_AVAILABLE:
    from ogmkdev.frame import icons, theme
    from ogmkdev.frame.explorer_tree import ICON, KEY
    from ogmkdev.frame.staging_view import WARNING, key_of

NOTHING_LISTENS = "tcp://127.0.0.1:1"  # a port nobody listens on: the connection is refused at once
EVERYTHING = ["eu", "eu/pods", "eu/pod/shop-pod", "eu/container/cache", "eu/containers", "eu/container/web", "eu/container/worker"]


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class StagingTabTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.fake = machine_with_things()
        self.fake.start()
        self.addCleanup(self.fake.stop)
        self.connect(f"eu={self.fake.uri}")

    def connect(self, rows, refresh="0"):
        """The machines of the project: the rows of the setting (``NAME=URI; NAME=URI``), and how often the tab asks them again."""
        SettingsStore(self.folder).apply("project", {STAGING_KEY: rows, "ogmkdev_staging_refresh": refresh})

    def shown(self, until="eu/container/web"):
        """A frame whose Staging tab is shown and has the machines, once the row ``until`` is in its tree."""
        frame = self.frame()
        frame.show_staging_view()
        self.assertTrue(pump_until(lambda: until in frame.staging_view.keys(), timeout=30), f"{until} is not in the tab")
        return frame, frame.staging_view

    @staticmethod
    def check_mark(view, machine, kind="", name=""):
        """A click on the check mark of a row: the renderer says the row was toggled, as it does for a click."""
        iterator = view.element.find(key_of(machine, kind, name))
        toggle = view.tree.get_column(2).get_cells()[0]
        toggle.emit("toggled", view.store.get_path(iterator).to_string())

    @staticmethod
    def has_check_mark(view, machine, kind="", name=""):
        """Whether the tree draws a check mark for the row (a row that cannot be clicked has none)."""
        column = view.tree.get_column(2)
        column.cell_set_cell_data(view.store, view.element.find(key_of(machine, kind, name)), False, False)
        return column.get_cells()[0].get_property("visible")

    @staticmethod
    def word(view, machine, kind="", name=""):
        return view.cells(machine, kind, name)["word"]

    @staticmethod
    def arrivals(view):
        """A list that gets an entry each time the tab is given the machines (the frame calls ``show``)."""
        arrived = []
        shown = view.show

        def show(*args, **kwargs):
            shown(*args, **kwargs)
            arrived.append(time.monotonic())

        view.show = show
        return arrived

    @staticmethod
    def icons_of(view):
        """The icon of every row of the tree, with its key."""
        found = {}
        view.store.foreach(lambda model, _path, iterator: found.update({model[iterator][KEY]: model[iterator][ICON]}) or False)
        return found

    # ------------------------------------------------------------------------------------------ the tab and its rows

    def test_the_tab_is_a_tool_of_the_bottom_panel_and_its_service_is_one_of_the_services(self):
        frame = self.frame()
        titles = [frame.bottom.get_tab_label_text(frame.bottom.get_nth_page(index)) for index in range(frame.bottom.get_n_pages())]
        self.assertIn("Staging", titles)
        self.assertEqual(titles.index("Staging"), frame.bottom.page_num(frame.staging_view))
        status = frame.manage.services.status("staging")
        self.assertEqual(("job", "Staging", "idle"), (status.kind, status.group, status.state))
        pump_until(lambda: False, timeout=1.2)  # a few ticks of the timer
        self.assertEqual([], self.fake.requests, "nobody asks the machines before the tab is shown")

    def test_a_machine_has_pods_and_containers_as_rows_with_a_symbol_each_and_no_folders(self):
        frame, view = self.shown()
        self.assertEqual(EVERYTHING, view.keys())
        machine = view.cells("eu")
        self.assertEqual(("eu", icons.MACHINE), (machine["name"], machine["icon"]))
        self.assertEqual("Podman 4.9.3, 2 of 3 containers running", machine["word"])
        pods, containers = view.cells("eu", "pods"), view.cells("eu", "containers")
        self.assertEqual(("Pods (1)", icons.POD), (pods["name"], pods["icon"]))
        self.assertEqual(("Containers (2)", icons.CONTAINER), (containers["name"], containers["icon"]))
        self.assertEqual(icons.POD, view.cells("eu", "pod", "shop-pod")["icon"])
        self.assertEqual(icons.CONTAINER, view.cells("eu", "container", "cache")["icon"])
        self.assertEqual("1 machine(s), 1 reachable", view.summary.get_text())
        self.assertEqual({icons.MACHINE, icons.POD, icons.CONTAINER}, set(self.icons_of(view).values()),
                         "what a row is shows in its symbol, and none of them is a folder")

    def test_the_words_the_colours_and_the_check_marks_say_what_runs(self):
        frame, view = self.shown()
        web, worker = view.cells("eu", "container", "web"), view.cells("eu", "container", "worker")
        self.assertEqual(("running", True, True), (web["word"], web["running"], web["editable"]))
        self.assertEqual(theme.role_colour(frame.mode, "test"), web["word_colour"], "what runs has the green of the tests")
        self.assertEqual(("exited (1)", False, True), (worker["word"], worker["running"], worker["editable"]))
        self.assertEqual(view.error, worker["word_colour"], "a container that ended with an error code is red")
        pod = view.cells("eu", "pod", "shop-pod")
        self.assertEqual(("running", True), (pod["word"], pod["running"]))
        self.assertEqual("running", self.word(view, "eu", "container", "cache"), "the containers of a pod are below it")
        self.assertTrue(all("infra" not in key for key in view.keys()), "the infra container of a pod is Podman's own")

    def test_only_what_can_be_started_or_stopped_has_a_check_mark(self):
        frame, view = self.shown()
        for row in (("eu",), ("eu", "pods"), ("eu", "containers")):
            self.assertFalse(self.has_check_mark(view, *row), row)
        for row in (("eu", "pod", "shop-pod"), ("eu", "container", "cache"), ("eu", "container", "web"),
                    ("eu", "container", "worker")):
            self.assertTrue(self.has_check_mark(view, *row), row)

    def test_the_line_under_the_tree_says_what_the_selected_row_is(self):
        frame, view = self.shown()
        self.assertIn("Select a machine", view.info.get_text())
        view.select("eu", "container", "web")
        info = view.info.get_text()
        self.assertIn("eu: container web: running for 2 hours", info)
        self.assertIn("image docker.io/library/nginx:1.27", info)
        self.assertIn("ports 8080→80", info)
        view.select("eu", "container", "worker")
        self.assertIn("exited with code 1", view.info.get_text())
        view.select("eu", "pod", "shop-pod")
        self.assertIn("1 of 1 containers running", view.info.get_text())
        view.select("eu")
        self.assertIn(f"eu at {self.fake.uri}", view.info.get_text())

    # --------------------------------------------------------------------------------------- a machine that is not there

    def test_a_machine_that_does_not_answer_is_one_row_with_its_reason_and_the_others_are_shown(self):
        self.connect(f"eu={self.fake.uri}; lab={NOTHING_LISTENS}")
        frame, view = self.shown("lab/problem")
        self.assertEqual([*EVERYTHING, "lab", "lab/problem"], view.keys())
        lab, problem = view.cells("lab"), view.cells("lab", "problem")
        self.assertEqual((icons.MACHINE, view.error), (lab["icon"], lab["word_colour"]))
        self.assertIn("unreachable", lab["word"])
        self.assertEqual((WARNING, view.error), (problem["icon"], problem["colour"]))
        self.assertNotEqual("", problem["name"], "the row says why")
        self.assertFalse(self.has_check_mark(view, "lab", "problem"))
        self.assertEqual("2 machine(s), 1 reachable", view.summary.get_text())
        view.select("lab")
        self.assertIn(f"lab at {NOTHING_LISTENS}", view.info.get_text())

    def test_a_row_that_is_no_connection_is_told_under_the_tree_and_its_secret_is_not(self):
        self.connect(f"eu={self.fake.uri}; web=ssh://deploy:hunter2@host/run/podman.sock; bad name=unix")
        frame, view = self.shown()
        self.assertEqual("1 machine(s), 1 reachable", view.summary.get_text())
        notes = view.notes.get_text()
        self.assertIn("web: a connection holds no password", notes)
        self.assertIn("'bad name' is no name", notes)
        for text in (notes, view.info.get_text(), view.summary.get_text(), frame.status.get_text(), " ".join(view.keys())):
            self.assertNotIn("hunter2", text)
        self.assertEqual(EVERYTHING, view.keys(), "a row that is no connection is no machine")

    def test_without_connections_the_tab_says_where_they_are_made(self):
        self.connect("")
        frame = self.frame()
        frame.show_staging_view()
        view = frame.staging_view
        self.assertTrue(pump_until(lambda: view.summary.get_text() == "no machines", timeout=30))
        self.assertEqual([], view.keys())
        self.assertIn("Settings", view.notes.get_text())
        self.assertEqual([], self.fake.requests, "no machine, no question")

    # ----------------------------------------------------------------------------------------------- start and stop

    def test_the_check_mark_starts_what_is_stopped_and_stops_what_runs(self):
        frame, view = self.shown()
        self.check_mark(view, "eu", "container", "worker")
        worker = view.cells("eu", "container", "worker")
        self.assertEqual(("starting…", False), (worker["word"], worker["editable"]), "the row says so at once, and cannot be clicked")
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "worker") == "running", timeout=30))
        self.assertEqual("running", self.fake.state_of("worker"))
        worker = view.cells("eu", "container", "worker")
        self.assertEqual((True, True), (worker["running"], worker["editable"]))
        self.assertEqual(1, len(self.fake.asked("POST", "/containers/worker/start")))
        self.assertIn("worker started on eu", frame.status.get_text())
        self.assertIn("3 of 3 containers running", view.cells("eu")["word"], "the machine counts what runs now")

        self.check_mark(view, "eu", "container", "web")
        self.assertEqual("stopping…", self.word(view, "eu", "container", "web"))
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "web") == "exited", timeout=30))
        self.assertEqual("exited", self.fake.state_of("web"))
        stops = self.fake.asked("POST", "/containers/web/stop")
        self.assertEqual(1, len(stops))
        self.assertTrue(stops[0].endswith("/libpod/containers/web/stop?timeout=10"), stops[0])
        self.assertFalse(view.cells("eu", "container", "web")["running"])
        self.assertIn("web stopped on eu", frame.status.get_text())

    def test_the_buttons_follow_the_selected_row_and_start_and_stop_it(self):
        frame, view = self.shown()

        def sensitive():
            return {action: button.get_sensitive() for action, button in view.buttons.items()}

        self.assertEqual({"start": False, "stop": False, "refresh": True}, sensitive(), "nothing is selected")
        view.select("eu", "container", "web")
        self.assertEqual({"start": False, "stop": True, "refresh": True}, sensitive())
        view.select("eu", "container", "worker")
        self.assertEqual({"start": True, "stop": False, "refresh": True}, sensitive())
        for row in (("eu",), ("eu", "pods"), ("eu", "containers")):
            view.select(*row)
            self.assertEqual({"start": False, "stop": False, "refresh": True}, sensitive(), row)
        view.select("eu", "container", "worker")
        view.buttons["start"].emit("clicked")
        self.assertEqual("starting…", self.word(view, "eu", "container", "worker"))
        self.assertEqual({"start": False, "stop": False, "refresh": True}, sensitive(), "what was asked is not asked again")
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "worker") == "running", timeout=30))
        self.assertEqual({"start": False, "stop": True, "refresh": True}, sensitive(), "the buttons follow the new state")
        view.buttons["stop"].emit("clicked")
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "worker").startswith("exited"), timeout=30))
        self.assertEqual({"start": True, "stop": False, "refresh": True}, sensitive())

    def test_a_pod_is_started_and_stopped_with_its_containers(self):
        frame, view = self.shown()
        view.select("eu", "pod", "shop-pod")
        view.buttons["stop"].emit("clicked")
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "pod", "shop-pod") == "exited", timeout=30))
        self.assertEqual("exited", self.word(view, "eu", "container", "cache"), "its containers went down with it")
        stops = self.fake.asked("POST", "/pods/shop-pod/stop")
        self.assertEqual(1, len(stops))
        self.assertIn("t=10", stops[0])
        self.assertEqual("shop-pod", view.selected()[1].name, "the pod is still the selected row")
        view.buttons["start"].emit("clicked")
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "pod", "shop-pod") == "running"
                                   and self.word(view, "eu", "container", "cache") == "running", timeout=30))
        self.assertEqual(1, len(self.fake.asked("POST", "/pods/shop-pod/start")))

    def test_a_start_that_fails_says_why_and_the_row_is_as_it_was(self):
        self.fake.fails["worker"] = "port 8080 is already in use"
        frame, view = self.shown()
        view.select("eu", "container", "worker")
        view.buttons["start"].emit("clicked")
        self.assertTrue(pump_until(lambda: "port 8080 is already in use" in view.notes.get_text(), timeout=30))
        self.assertIn("container worker on eu: ", view.notes.get_text())
        self.assertIn("port 8080 is already in use", frame.status.get_text())
        worker = view.cells("eu", "container", "worker")
        self.assertEqual(("exited (1)", False, True), (worker["word"], worker["running"], worker["editable"]))
        self.assertEqual("exited", self.fake.state_of("worker"))
        self.assertTrue(view.buttons["start"].get_sensitive(), "it can be tried again")

    def test_a_thing_that_is_in_the_state_asked_for_is_no_error(self):
        frame, view = self.shown()
        machine = view.machines[0]
        view.do("start", machine, machine.find("container", "web"))  # it runs already: the service answers 304
        self.assertTrue(pump_until(lambda: "running already" in frame.status.get_text(), timeout=30))
        self.assertEqual("running", self.word(view, "eu", "container", "web"))
        self.assertTrue(view.cells("eu", "container", "web")["editable"], "it is not asked any more")
        self.assertEqual("", view.notes.get_text())

    def test_the_tab_has_no_other_action_than_start_stop_and_refresh(self):
        frame, view = self.shown()
        self.assertEqual(["start", "stop", "refresh"], list(view.buttons))
        self.assertEqual(["Start", "Stop", "Refresh"], [button.get_label() for button in view.buttons.values()])
        self.assertEqual({"GET"}, {method for method, _path in self.fake.requests} - {"HEAD"}, "asking only reads")

    # ------------------------------------------------------------------------------------------------- asking again

    def test_asking_again_keeps_the_selection_and_the_rows_that_were_closed(self):
        frame, view = self.shown()
        view.select("eu", "container", "web")
        view.tree.collapse_row(view.store.get_path(view.element.find("eu/pods")))
        arrived = self.arrivals(view)
        view.buttons["refresh"].emit("clicked")
        self.assertTrue(pump_until(lambda: len(arrived) >= 1, timeout=30))
        self.assertEqual("eu/container/web", view.element.selected_key())
        self.assertFalse(view.tree.row_expanded(view.store.get_path(view.element.find("eu/pods"))), "closed stays closed")
        self.assertTrue(view.tree.row_expanded(view.store.get_path(view.element.find("eu/containers"))))
        self.assertTrue(view.buttons["stop"].get_sensitive())

    def test_what_changes_on_the_machine_shows_with_the_next_question(self):
        frame, view = self.shown()
        self.fake.add_container("fresh", state="running")
        self.fake.containers["web"]["State"] = "exited"
        arrived = self.arrivals(view)
        view.buttons["refresh"].emit("clicked")
        self.assertTrue(pump_until(lambda: len(arrived) >= 1, timeout=30))
        self.assertIn("eu/container/fresh", view.keys())
        self.assertEqual("exited", self.word(view, "eu", "container", "web"))
        self.assertEqual("Containers (3)", view.cells("eu", "containers")["name"])

    def test_the_tab_asks_again_by_itself_while_it_is_on_top_and_not_when_it_is_not(self):
        self.connect(f"eu={self.fake.uri}", refresh="1")
        frame, view = self.shown()
        arrived = self.arrivals(view)
        self.assertTrue(pump_until(lambda: len(arrived) >= 2, timeout=30), "the tab asks the machines every second")
        frame.show_tool("console")
        self.assertFalse(frame.tool_on_top("staging"))
        pump_until(lambda: not frame.staging_service.busy, timeout=10)
        pump_until(lambda: False, timeout=0.4)  # an answer that is on its way arrives
        count = len(arrived)
        pump_until(lambda: False, timeout=3.2)
        self.assertEqual(count, len(arrived), "a tab nobody sees asks nobody")
        frame.show_tool("staging")
        self.assertTrue(pump_until(lambda: len(arrived) > count, timeout=10), "and it asks again when it is seen")

    def test_with_zero_seconds_the_tab_asks_only_when_it_is_shown_and_when_it_is_asked_to(self):
        frame, view = self.shown()
        arrived = self.arrivals(view)
        pump_until(lambda: False, timeout=2.6)
        self.assertEqual([], arrived, "no timer asks")
        view.buttons["refresh"].emit("clicked")
        self.assertTrue(pump_until(lambda: len(arrived) == 1, timeout=30))

    # ---------------------------------------------------------------------------------- the menu and the services

    def test_the_tools_menu_shows_the_tab_asks_the_machines_and_starts_and_stops_the_selected_row(self):
        frame = self.frame()
        for action in ("show-staging", "refresh-staging", "staging-start", "staging-stop"):
            self.assertIsNotNone(frame.lookup_action(action), action)
        entries = {item.action: (path, item.label) for path, item in frame.manage.menus.walk() if "staging" in item.action}
        self.assertEqual({"show-staging": (("Tools", "Staging"), "Show Staging"),
                          "refresh-staging": (("Tools", "Staging"), "Refresh Machines"),
                          "staging-start": (("Tools", "Staging"), "Start Selected"),
                          "staging-stop": (("Tools", "Staging"), "Stop Selected")}, entries)
        frame.lookup_action("show-staging").activate(None)
        view = frame.staging_view
        self.assertTrue(frame.tool_on_top("staging"))
        self.assertTrue(pump_until(lambda: "eu/container/web" in view.keys(), timeout=30))
        view.select("eu")  # a machine is nothing to start
        frame.lookup_action("staging-start").activate(None)
        self.assertEqual("select a pod or a container in the Staging tab first", frame.status.get_text())
        view.select("eu", "container", "worker")
        frame.lookup_action("staging-start").activate(None)
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "worker") == "running", timeout=30))
        frame.lookup_action("staging-start").activate(None)
        self.assertEqual("container worker on eu is running: it cannot be started", frame.status.get_text())
        frame.lookup_action("staging-stop").activate(None)
        self.assertTrue(pump_until(lambda: self.word(view, "eu", "container", "worker").startswith("exited"), timeout=30))
        frame.lookup_action("staging-stop").activate(None)
        self.assertEqual("container worker on eu is exited: it cannot be stopped", frame.status.get_text())
        arrived = self.arrivals(view)
        frame.lookup_action("refresh-staging").activate(None)
        self.assertTrue(pump_until(lambda: len(arrived) >= 1, timeout=30))

    def test_the_services_tab_asks_the_machines_and_stop_gives_the_question_up(self):
        frame = self.frame()
        view = frame.staging_view
        self.assertEqual([], view.keys())
        self.assertNotIsInstance(frame.manage.services.start("staging"), Failure)
        self.assertTrue(pump_until(lambda: "eu/container/web" in view.keys(), timeout=30))
        self.fake.delay = 3.0  # the machine is slow now
        frame.refresh_staging()
        self.assertTrue(pump_until(lambda: frame.staging_service.busy, timeout=10))
        self.assertEqual("running", frame.manage.services.status("staging").state)
        self.assertNotIsInstance(frame.manage.services.stop("staging"), Failure)
        self.assertEqual("staging stopped", frame.status.get_text())
        self.assertTrue(pump_until(lambda: not frame.staging_service.busy, timeout=30), "the question is given up")
        self.fake.delay = 0.0
        self.assertEqual("idle", frame.manage.services.status("staging").state)

    def test_closing_the_frame_ends_the_service_and_the_timer(self):
        self.connect(f"eu={self.fake.uri}", refresh="1")
        frame, view = self.shown()
        self.assertNotEqual(0, frame._staging_source)
        frame.close()
        self.assertTrue(frame.staging_service.closed)
        self.assertEqual(0, frame._staging_source)
        asked = len(self.fake.requests)
        pump_until(lambda: False, timeout=2.5)
        self.assertEqual(asked, len(self.fake.requests), "no question is asked after the frame is closed")


if __name__ == "__main__":
    unittest.main()
