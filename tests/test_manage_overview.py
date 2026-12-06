"""``Manage`` holds the facades and the shared kits; the overview shows a developer everything the application is made of."""

import contextlib
import io
import os
import runpy
import tempfile
import unittest

from ogmkdev.kit.widgets import Widget
from ogmkdev.manage import Manage
from ogmkdev.manage.dialogs import Dialogs
from ogmkdev.manage.services import Services
from ogmkdev.manage.settings import Settings
from ogmkdev.manage.storage import Storage
from ogmkdev.manage.widgets import Widgets
from ogmkdev.manage.windows import Windows


class ManageTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.folder = self._directory.name
        self._previous = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self.folder, "xdg")
        self.project = os.path.join(self.folder, "project")
        os.makedirs(self.project)
        self.manage = Manage(self.project, config_folder=os.path.join(self.folder, "config"),
                             global_settings=os.path.join(self.folder, "config", ".editorconfig"))

    def tearDown(self):
        if self._previous is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._previous
        self._directory.cleanup()

    def test_it_holds_one_facade_of_each(self):
        for name, kind in (("widgets", Widgets), ("windows", Windows), ("dialogs", Dialogs), ("storage", Storage),
                           ("settings", Settings), ("services", Services)):
            self.assertIsInstance(getattr(self.manage, name), kind)

    def test_the_facades_work_together(self):
        # a question is a window of the windows facade, and the layout is kept by the storage facade
        got = []
        self.manage.dialogs.backend.feed("an answer")  # the backend of the facade is what answers
        self.manage.dialogs.text("Ask", "Say:", got.append)
        self.assertEqual(["an answer"], got)
        self.manage.widgets.register(Widget("tests", "Tests", "bottom"))
        self.manage.widgets.move("tests", "right")
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "config", "ui.json")))

    def test_the_menus_and_the_hover_surface_are_shared(self):
        self.manage.menus.menu("Tools").add("Do it", "tools.do")
        self.assertEqual(["Tools"], self.manage.menus.titles())
        self.manage.surface.provide("ext", lambda place: [])
        self.assertEqual(["ext"], self.manage.surface.names())

    def test_closing_stops_the_services_and_keeps_the_layout_and_windows(self):
        running = {"on": True}
        self.manage.services.adopt("job", state=lambda: "running" if running["on"] else "stopped",
                                   stop=lambda: running.update(on=False))
        self.manage.widgets.register(Widget("tests", "Tests", "bottom"))
        self.manage.widgets.autosave = False
        self.manage.widgets.move("tests", "left")
        self.manage.close()
        self.assertFalse(running["on"])
        again = Manage(self.project, config_folder=os.path.join(self.folder, "config"))
        again.widgets.register(Widget("tests", "Tests", "bottom"))
        again.widgets.load()
        self.assertEqual("left", again.widgets.layout.side_of("tests"))

    def test_a_project_change_moves_the_per_project_facades(self):
        other = os.path.join(self.folder, "other")
        os.makedirs(other)
        self.manage.storage.namespace("n").set("k", "mine")
        self.manage.settings.put("project", "indent_size", "2")
        self.manage.use_project(other)
        self.assertIsNone(self.manage.storage.namespace("n").get("k"))
        self.assertEqual("default", self.manage.settings.source("indent_size"))

    def test_the_overview_has_a_section_for_each_part(self):
        self.manage.widgets.register(Widget("tests", "Tests", "bottom", pinned=True))
        self.manage.services.adopt("indexer", description="builds the index")
        self.manage.menus.menu("File").add("Open", "file.open")
        self.manage.surface.provide("diagnostics", lambda place: [])
        text = self.manage.overview()
        for title in ("Widgets", "Windows", "Services", "Storage", "Settings", "Menus", "Hover and clicks"):
            self.assertIn(f"\n{title}\n" if title != "Widgets" else "Widgets\n", "\n" + text + "\n")
        self.assertIn("tests*!", text)
        self.assertIn("indexer", text)
        self.assertIn("1 menu(s), 1 action(s): File", text)
        self.assertIn("providers: diagnostics", text)

    def test_the_overview_of_an_empty_application_says_none_instead_of_nothing(self):
        text = Manage(self.project, config_folder=os.path.join(self.folder, "empty")).overview()
        self.assertIn("  no services", text)
        self.assertIn("providers: none", text)

    def test_python_dash_m_prints_the_map_of_the_kits_and_the_facades(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            runpy.run_module("ogmkdev.manage", run_name="__main__")
        text = out.getvalue()
        self.assertIn("Kits (ogmkdev/kit): widgets, windows, dialogs, storage, settings, menus, interact, channels", text)
        self.assertIn("Facades (ogmkdev/manage): widgets, windows, dialogs, storage, settings, services", text)
        self.assertIn("Hover and clicks", text)


if __name__ == "__main__":
    unittest.main()
