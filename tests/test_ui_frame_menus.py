"""The menu bar and the toolbar of the frame: every entry names a Frame method or a Howl command, the action names are
unique, the menus offer the items of the former GTK 3 window, the Tools menu groups its entries in submenus, and every
toolbar icon exists in the icon theme of the frame.

The frame builds its menu bar and its context menu from the menu kit (``manage.menus`` and ``manage.contexts``), whose first
content is the tables of ``ogmkdev.frame.menus``: an entry that a part of the program adds to the kit is a menu entry once
``rebuild_menus`` has run, and the entries of the context menu are asked for when it opens.

The menu table needs no GTK. The target tests need PyGObject with GTK 4; the kit tests and the icon test need a display and
libhowl.so.
"""

import unittest

from ogmkdev.frame.menus import MENUS, Group, all_actions, menu_path
from ogmkdev.kit.menus import Menu
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until

try:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, Gtk  # noqa: E402

    from ogmkdev.frame.window import TOOLBAR, Frame  # noqa: E402

    MENUS_AVAILABLE = True
except Exception:  # pragma: no cover - reported as a skip
    MENUS_AVAILABLE = False


def _labels_of(title):
    """The labels of every action of the menu ``title``, the actions of its submenus included."""
    return [entry[0] for path, entry in all_actions() if path[0] == title]


class MenuTableTests(unittest.TestCase):
    def test_the_action_names_are_unique(self):
        names = [entry[1] for _path, entry in all_actions()]
        self.assertEqual(len(names), len(set(names)), "duplicate action names in the menu bar")

    def test_the_tools_menu_groups_its_entries_in_submenus(self):
        tools = dict(MENUS)["Tools"]
        self.assertEqual(["Navigate", "New Component", "Index", "Tests", "Git"],
                         [entry.label for entry in tools if isinstance(entry, Group)])
        outside = [entry for entry in tools if entry is not None and not isinstance(entry, Group)]
        self.assertLessEqual(len(outside), 3, "the Tools menu keeps few entries outside its submenus")

    def test_the_menu_path_names_the_submenus_of_an_action(self):
        self.assertEqual("Tools > Navigate > Show Structure", menu_path("show-structure"))
        self.assertEqual("Tools > Git > Show Git Changes", menu_path("show-git"))
        self.assertEqual("File > Save", menu_path("save"))

    def test_the_menus_offer_the_items_of_the_former_gtk3_window(self):
        self.assertIn("Save", _labels_of("File"))
        self.assertIn("Toggle Breakpoint", _labels_of("Run"))
        self.assertIn("Find Usages...", _labels_of("Edit"))
        self.assertIn("Local History", _labels_of("Edit"))
        self.assertIn("Show Git Changes", _labels_of("Tools"))
        self.assertIn("Run Selected Runner", _labels_of("Tools"))
        self.assertIn("About", _labels_of("Help"))


@unittest.skipUnless(MENUS_AVAILABLE, "needs PyGObject with GTK 4")
class MenuTargetTests(unittest.TestCase):
    def test_every_menu_and_toolbar_entry_names_a_frame_method_or_a_howl_command(self):
        targets = [(path[0], label, target) for path, (label, _name, _accelerator, target) in all_actions()]
        targets += [("toolbar", tooltip, target) for item in TOOLBAR if item not in (None, "spacer")
                    for _icon, tooltip, target in [item]]
        for title, label, target in targets:
            if target.startswith("howl:"):
                continue
            with self.subTest(menu=title, item=label):
                self.assertTrue(callable(getattr(Frame, target, None)), f"no Frame method {target!r}")


def flatten(model, path=()):
    """(menu path, label, action) of every entry of a Gio menu model, in order: a submenu adds its label to the path, a section
    (what a separator makes) does not."""
    for index in range(model.get_n_items()):
        label = model.get_item_attribute_value(index, "label", None)
        action = model.get_item_attribute_value(index, "action", None)
        submenu = model.get_item_link(index, Gio.MENU_LINK_SUBMENU)
        section = model.get_item_link(index, Gio.MENU_LINK_SECTION)
        if submenu is not None:
            yield from flatten(submenu, path + (label.unpack(),))
        elif section is not None:
            yield from flatten(section, path)
        else:
            yield path, label.unpack() if label else "", action.unpack() if action else ""


def sections_of(model):
    """How many sections a Gio menu model has directly (the parts a separator divides it in)."""
    return sum(1 for index in range(model.get_n_items()) if model.get_item_link(index, Gio.MENU_LINK_SECTION) is not None)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class KitMenuTests(FrameTestCase):
    """The menu bar and the context menu of the frame are built from the menu kit."""

    def menu_bar(self, frame):
        return list(flatten(frame._menu_model))

    def test_the_menu_bar_has_the_menus_and_entries_of_the_kit(self):
        frame = self.frame()
        entries = self.menu_bar(frame)
        titles = []
        for path, _label, _action in entries:
            if path and path[0] not in titles:
                titles.append(path[0])
        self.assertEqual(frame.manage.menus.titles(), titles)
        self.assertEqual(["File", "Edit", "View", "Tools", "Settings", "Run", "Help"], titles)
        actions = {action for _path, _label, action in entries}
        for name in frame.manage.menus.actions():
            with self.subTest(action=name):
                self.assertIn(f"win.{name}", actions)

    def test_the_kit_has_every_entry_of_the_tables(self):
        frame = self.frame()
        in_kit = sorted((" > ".join(path), item.action) for path, item in frame.manage.menus.walk())
        in_table = sorted((" > ".join(path), entry[1]) for path, entry in all_actions())
        self.assertEqual(in_table, in_kit)
        self.assertEqual([], frame.manage.menus.duplicates())

    def test_the_edit_menu_has_the_multiple_cursor_entries_in_a_submenu(self):
        frame = self.frame()
        found = [(label, action) for path, label, action in self.menu_bar(frame) if path == ("Edit", "Multiple Cursors")]
        self.assertEqual(["win.select-next-occurrence", "win.select-all-occurrences", "win.add-caret-above",
                          "win.add-caret-below", "win.split-selection-into-lines", "win.toggle-column-mode"],
                         [action for _label, action in found])

    def test_a_separator_of_the_kit_is_a_section_of_the_menu(self):
        frame = self.frame()
        model = frame._menu_model
        edit = [model.get_item_link(index, Gio.MENU_LINK_SUBMENU) for index in range(model.get_n_items())
                if model.get_item_attribute_value(index, "label", None).unpack() == "Edit"][0]
        self.assertGreaterEqual(sections_of(edit), 4)

    def test_the_view_menu_keeps_the_tool_windows_and_the_theme_items(self):
        frame = self.frame()
        view = [(label, action) for path, label, action in self.menu_bar(frame) if path[:1] == ("View",)]
        actions = [action for _label, action in view]
        for expected in ("win.restore-panels", "win.panel-left", "win.panel-bottom", "win.panel-right", "win.dark-theme",
                         "win.tool-files", "win.tool-console"):
            self.assertIn(expected, actions)

    def test_file_open_recent_follows_open_folder(self):
        frame = self.frame()
        file_menu = [(path, action) for path, _label, action in self.menu_bar(frame) if path[:1] == ("File",)]
        at = file_menu.index((("File",), "win.open-folder"))
        self.assertEqual((("File", "Open Recent"), "win.recent-none"), file_menu[at + 1], "the placeholder of an empty list")

    # ---------------------------------------------------------------------------- what a part of the program adds

    def test_an_entry_added_to_the_kit_is_a_menu_entry_after_the_menus_are_rebuilt(self):
        frame = self.frame()
        ran = []
        frame.manage.menus.extend("Tools/Navigate", "Show Metrics", "show-metrics", lambda: ran.append("metrics"),
                                  "<Control><Alt>m", after="show-structure")
        self.assertNotIn("win.show-metrics", [action for _p, _l, action in self.menu_bar(frame)], "not before the rebuild")
        frame.rebuild_menus()
        navigate = [action for path, _label, action in self.menu_bar(frame) if path == ("Tools", "Navigate")]
        self.assertEqual(navigate.index("win.show-structure") + 1, navigate.index("win.show-metrics"), "where it was asked")
        frame.lookup_action("show-metrics").activate(None)
        self.assertEqual(["metrics"], ran, "the action runs the function of the entry")
        self.assertEqual(["<Control><Alt>m"], list(self.app.get_accels_for_action("win.show-metrics")))

    def test_an_entry_that_leaves_the_kit_leaves_the_menu_and_gives_its_key_back(self):
        frame = self.frame()
        frame.manage.menus.extend("Tools", "Gone Soon", "gone-soon", lambda: None, "<Control><Alt>g")
        frame.rebuild_menus()
        self.assertIn("win.gone-soon", [action for _p, _l, action in self.menu_bar(frame)])
        self.assertTrue(frame.manage.menus.remove("gone-soon"))
        frame.rebuild_menus()
        self.assertNotIn("win.gone-soon", [action for _p, _l, action in self.menu_bar(frame)])
        self.assertEqual([], list(self.app.get_accels_for_action("win.gone-soon")))

    def test_a_menu_of_its_own_comes_after_the_others(self):
        frame = self.frame()
        frame.manage.menus.menu("Extras").add("Do It", "do-it", lambda: None)
        frame.rebuild_menus()
        titles = []
        for path, _label, _action in self.menu_bar(frame):
            if path and path[0] not in titles:
                titles.append(path[0])
        self.assertEqual("Extras", titles[-1])

    def test_a_when_decides_for_the_frame_whether_the_entry_is_there(self):
        frame = self.frame()
        frame.manage.menus.extend("Tools", "Sometimes", "sometimes", lambda: None, when=lambda f: bool(getattr(f, "_show", False)))
        frame.rebuild_menus()
        self.assertNotIn("win.sometimes", [action for _p, _l, action in self.menu_bar(frame)])
        frame._show = True
        frame.rebuild_menus()
        self.assertIn("win.sometimes", [action for _p, _l, action in self.menu_bar(frame)])

    def test_an_entry_target_can_be_a_function_a_howl_command_or_a_method_of_the_frame(self):
        frame = self.frame()
        ran, commands = [], []
        frame._run_target(lambda: ran.append("function"))
        self.assertEqual(["function"], ran)
        frame.editors.command = lambda name: commands.append(name) or True
        frame._run_target("howl:editor-select-all")
        self.assertEqual(["editor-select-all"], commands)
        frame._run_target("no_such_method")  # a name that is nothing does not fail: the status says so
        self.assertIn("no such command", frame.status.get_text())

    def test_search_everywhere_finds_what_was_added_to_the_menus(self):
        frame = self.frame()
        ran = []
        frame.manage.menus.extend("Tools/Navigate", "Show Metrics", "show-metrics", lambda: ran.append("metrics"),
                                  "<Control><Alt>m")
        candidates = [candidate for candidate in frame._search_candidates() if candidate.category == "action"]
        found = [candidate for candidate in candidates if candidate.label == "Tools > Navigate > Show Metrics"]
        self.assertEqual(1, len(found))
        self.assertEqual("<Control><Alt>m", found[0].detail)
        frame.activate_candidate(found[0])
        self.assertEqual(["metrics"], ran)
        self.assertIn("Edit > Multiple Cursors > Select All Occurrences", [candidate.label for candidate in candidates])

    # ------------------------------------------------------------------------------------------- context menu

    def test_the_context_menu_is_built_when_it_is_asked_for(self):
        frame = self.frame()
        labels = [label for _path, label, _action in flatten(frame.context_model("editor"))]
        self.assertEqual(["Cut", "Copy", "Paste", "Select All", "Go to Definition", "Toggle Breakpoint",
                          "Fold or Unfold Block", "Show Current File in Files"], labels)

    def test_the_things_under_the_pointer_bring_their_entries_first(self):
        frame = self.frame()
        ran = []

        class Word:
            def context_menu(self):
                return [("Copy Word", "copy-word", lambda: ran.append("copied"))]

        entries = list(flatten(frame.context_model("editor", [Word()])))
        self.assertEqual("Copy Word", entries[0][1])
        self.assertEqual("win.copy-word", entries[0][2])
        self.assertIn("Cut", [label for _path, label, _action in entries], "the entries of the menu follow")
        frame.lookup_action("copy-word").activate(None)
        self.assertEqual(["copied"], ran)
        self.assertNotIn("Copy Word", [label for _path, label, _action in flatten(frame.context_model("editor"))])

    def test_the_things_of_the_surface_at_the_pointer_are_asked_for_their_entries(self):
        frame = self.frame()

        class Word:
            def context_menu(self):
                return [("Look Up", "look-up", lambda: None)]

        frame.manage.surface.provide("words", lambda place: [Word()])
        things = frame.manage.surface.touch(frame._place_at(10, 10)).menu()
        self.assertIn("Look Up", [label for _path, label, _action in flatten(frame.context_model("editor", things))])

    def test_an_entry_of_the_context_menu_has_a_when_for_the_frame(self):
        frame = self.frame()
        frame.manage.contexts.menu("editor").add("Only Sometimes", "only-sometimes", lambda: None,
                                                 when=lambda f: bool(getattr(f, "_show", False)))
        self.assertNotIn("Only Sometimes", [label for _p, label, _a in flatten(frame.context_model("editor"))])
        frame._show = True
        self.assertIn("Only Sometimes", [label for _p, label, _a in flatten(frame.context_model("editor"))])

    def test_the_place_under_the_pointer_names_the_file_that_has_the_focus(self):
        frame = self.frame()
        path = self.folder + "/notes.txt"
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("alpha\n")
        frame.open_file(path)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == path, timeout=10))
        place = frame._place_at(12.0, 34.0)
        self.assertEqual((path, 12.0, 34.0), (place.path, place.x, place.y))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ToolbarIconTests(FrameTestCase):
    def test_every_toolbar_icon_resolves_in_the_icon_theme_of_the_frame(self):
        self.frame()  # the frame sets its icon theme
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        # GTK draws the symbolic variant of a name the theme has only in that form (as Adwaita does)
        missing = [icon for item in TOOLBAR if item not in (None, "spacer")
                   for icon, _tooltip, _target in [item]
                   if not (theme.has_icon(icon) or theme.has_icon(icon + "-symbolic"))]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
