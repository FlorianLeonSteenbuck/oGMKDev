"""The menu bar and the toolbar of the frame: every entry names a Frame method or a Howl command, the action names are
unique, the menus offer the items of the former GTK 3 window, the Tools menu groups its entries in submenus, and every
toolbar icon exists in the icon theme of the frame.

The menu table needs no GTK. The target tests need PyGObject with GTK 4; the icon test needs a display and libhowl.so.
"""

import unittest

from ogmkdev.frame.menus import MENUS, Group, all_actions, menu_path
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase

try:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk  # noqa: E402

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
