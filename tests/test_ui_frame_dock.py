"""The tool panels of the frame on the widgets facade: the three sides, hiding and showing the tools, the menu that does it, the
tool windows, the layout kept for the next session, and the drag of a tab with the mouse (a side without a tab bar shows a
strip to drop it on).

Needs PyGObject with GTK 4 and a display (run under xvfb-run); the drags with the mouse also need xdotool. Otherwise they are
skipped.
"""

import os
import shutil
import unittest

from tests.frame_support import (GTK_AVAILABLE, SKIP_REASON, FrameTestCase, center_in, drag_with_mouse, pump_until,
                                 walk, write, x11_origin)

if GTK_AVAILABLE:
    from gi.repository import Gio, GLib, Gtk

LEFT = ["Files", "Run", "Hierarchy", "Structure", "History", "Git"]
BOTTOM = ["Console", "Tests", "Variables", "Problems", "Search", "TODO", "Changes", "Preview", "Index", "Resources", "Services",
          "Staging"]


def titles(notebook):
    return [notebook.get_tab_label_text(notebook.get_nth_page(index)) for index in range(notebook.get_n_pages())]


def on_top(notebook):
    return notebook.get_tab_label_text(notebook.get_nth_page(notebook.get_current_page()))


def activate(frame, name, parameter=None):
    """What a click on the menu item does: the action of the window runs."""
    action = frame.lookup_action(name)
    assert action is not None, f"the frame has no action {name!r}"
    action.activate(parameter)


def labels_in(model):
    """Every label in a menu model, its submenus and sections included, in order."""
    found = []
    for index in range(model.get_n_items()):
        label = model.get_item_attribute_value(index, "label", None)
        if label is not None:
            found.append(label.get_string())
        for link in ("submenu", "section"):
            inner = model.get_item_link(index, link)
            if inner is not None:
                found.extend(labels_in(inner))
    return found


def menu_titles(menu):
    """The labels of the sections of a menu model, and the labels in each one: [(section label, [item labels])]."""
    sections = []
    for index in range(menu.get_n_items()):
        section = menu.get_item_link(index, "section")
        label = menu.get_item_attribute_value(index, "label", None)
        items = [section.get_item_attribute_value(item, "label", None).get_string()
                 for item in range(section.get_n_items())]
        sections.append((label.get_string() if label is not None else "", items))
    return sections


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DockLayoutTests(FrameTestCase):
    def test_the_tools_sit_on_their_default_sides_in_their_order(self):
        frame = self.frame()
        self.assertEqual(LEFT, titles(frame.left))
        self.assertEqual(BOTTOM, titles(frame.bottom))
        self.assertEqual([], titles(frame.right))
        self.assertFalse(frame.right.get_visible(), "a side without a tool shown is closed")
        self.assertTrue(frame.left.get_visible() and frame.bottom.get_visible())

    def test_the_sides_share_one_drag_group_and_their_tabs_move(self):
        frame = self.frame()
        for notebook in (frame.left, frame.bottom, frame.right):
            self.assertEqual("ogmkdev-tools", notebook.get_group_name())
        for page in (frame.shell.page_of("console"), frame.shell.page_of("files")):
            notebook = page.get_ancestor(Gtk.Notebook)
            self.assertTrue(notebook.get_tab_detachable(page))
            self.assertTrue(notebook.get_tab_reorderable(page))

    def test_a_hidden_tool_is_not_in_a_notebook_and_comes_back_in_its_place_on_top(self):
        frame = self.frame()
        self.assertTrue(frame.hide_tool("problems"))
        self.assertNotIn("Problems", titles(frame.bottom))
        self.assertFalse(frame.widgets.is_shown("problems"))
        frame.show_tool("problems")
        self.assertEqual(BOTTOM, titles(frame.bottom))
        self.assertEqual("Problems", on_top(frame.bottom))

    def test_hidden_tools_keep_their_places_while_others_come_back(self):
        frame = self.frame()
        frame.hide_tool("tests")
        frame.hide_tool("problems")
        frame.show_tool("problems")
        self.assertEqual(["Console", "Variables", "Problems"], titles(frame.bottom)[:3])
        frame.show_tool("tests")
        self.assertEqual(BOTTOM, titles(frame.bottom))

    def test_a_side_with_every_tool_hidden_closes_and_a_tool_shown_opens_it(self):
        frame = self.frame()
        for name in list(frame.widgets.layout.on("bottom")):
            frame.hide_tool(name)
        self.assertFalse(frame.bottom.get_visible())
        self.assertFalse(frame.tool_on_top("console"))
        frame.show_tool("tests")
        self.assertTrue(frame.bottom.get_visible())
        self.assertEqual(["Tests"], titles(frame.bottom))
        self.assertTrue(frame.tool_on_top("tests"))

    def test_show_tool_puts_the_tab_on_top_and_the_others_are_not(self):
        frame = self.frame()
        frame.show_tool("search")
        self.assertTrue(frame.tool_on_top("search"))
        self.assertFalse(frame.tool_on_top("console"))
        self.assertEqual("Search", on_top(frame.bottom))
        frame.show_tool("git")
        self.assertTrue(frame.tool_on_top("git"))
        self.assertTrue(frame.tool_on_top("search"), "each side has its own tab on top")

    def test_a_tab_the_user_selects_is_the_one_on_top_in_the_layout(self):
        frame = self.frame()
        frame.bottom.set_current_page(frame.bottom.page_num(frame.shell.page_of("tests")))
        self.assertEqual("tests", frame.widgets.layout.top_of("bottom"))
        self.assertTrue(frame.tool_on_top("tests"))

    def test_the_view_menu_has_a_check_item_for_each_tool_and_it_hides_and_shows_the_tool(self):
        frame = self.frame()
        action = frame.lookup_action("tool-problems")
        self.assertTrue(action.get_state().get_boolean())
        activate(frame, "tool-problems")
        self.assertFalse(frame.widgets.is_shown("problems"))
        self.assertFalse(frame.lookup_action("tool-problems").get_state().get_boolean())
        self.assertNotIn("Problems", titles(frame.bottom))
        activate(frame, "tool-problems")
        self.assertTrue(frame.widgets.is_shown("problems"))
        self.assertTrue(frame.lookup_action("tool-problems").get_state().get_boolean())
        self.assertEqual(BOTTOM, titles(frame.bottom))

    def test_the_tool_menu_lists_the_tools_by_side_and_follows_a_move(self):
        frame = self.frame()
        sections = menu_titles(frame._tool_menu)
        self.assertEqual([("Left", LEFT), ("Bottom", BOTTOM)], sections)
        frame.widgets.place("problems", "right")
        sections = menu_titles(frame._tool_menu)
        self.assertEqual(("Right", ["Problems"]), sections[-1])
        self.assertNotIn("Problems", dict(sections)["Bottom"])

    def test_the_menu_bar_has_the_tool_windows_and_the_panels_in_the_view_menu(self):
        frame = self.frame()
        bar = next(widget for widget in walk(frame) if isinstance(widget, Gtk.PopoverMenuBar))
        model = bar.get_menu_model()
        view = next(model.get_item_link(index, "submenu") for index in range(model.get_n_items())
                    if model.get_item_attribute_value(index, "label", None).get_string() == "View")
        labels = labels_in(view)
        for expected in ("Tool Windows", "Left Panel", "Bottom Panel", "Right Panel", "Restore Panels", "Problems", "Git"):
            self.assertIn(expected, labels)

    def test_the_view_menu_toggles_the_three_panels(self):
        frame = self.frame()
        self.assertTrue(frame.lookup_action("panel-bottom").get_state().get_boolean())
        self.assertFalse(frame.lookup_action("panel-right").get_state().get_boolean())
        activate(frame, "panel-bottom")
        self.assertFalse(frame.bottom.get_visible())
        self.assertFalse(frame.lookup_action("panel-bottom").get_state().get_boolean())
        activate(frame, "panel-bottom")
        self.assertTrue(frame.bottom.get_visible())
        self.assertEqual(BOTTOM, titles(frame.bottom), "closing a side loses no tool")
        activate(frame, "panel-right")
        self.assertFalse(frame.right.get_visible(), "a side with no tool cannot open")

    def test_the_tab_menu_moves_a_tool_to_another_side_and_hides_it(self):
        frame = self.frame()
        activate(frame, "tool-move", GLib.Variant.new_string("problems|right"))
        self.assertEqual(["Problems"], titles(frame.right))
        self.assertTrue(frame.right.get_visible())
        self.assertNotIn("Problems", titles(frame.bottom))
        activate(frame, "tool-hide", GLib.Variant.new_string("problems"))
        self.assertFalse(frame.right.get_visible())
        self.assertEqual([], titles(frame.right))
        frame.show_tool("problems")
        self.assertEqual(["Problems"], titles(frame.right), "it comes back on the side it was moved to")

    def test_a_tab_dropped_by_gtk_on_a_tab_bar_is_followed_by_the_layout(self):
        frame = self.frame()
        frame.hide_tool("tests")
        page = frame.shell.page_of("run")
        frame.left.detach_tab(page)
        frame.bottom.insert_page(page, Gtk.Label(label="Run"), 1)  # what a drop between Console and Variables does
        self.assertEqual("bottom", frame.widgets.layout.side_of("run"))
        self.assertEqual(("console", "tests", "run", "variables"), frame.widgets.layout.on("bottom")[:4],
                         "the place counts the tabs that are shown: it is not moved before the hidden tool")
        self.assertTrue(frame.bottom.get_tab_detachable(page))
        self.assertEqual("Run", on_top(frame.bottom))

    def test_a_tab_reordered_inside_its_side_is_followed_by_the_layout(self):
        frame = self.frame()
        page = frame.shell.page_of("git")
        frame.left.reorder_child(page, 1)
        self.assertEqual(("files", "git", "run"), frame.widgets.layout.on("left")[:3])

    def test_a_tool_of_an_extension_registers_with_its_own_side_and_place(self):
        frame = self.frame()
        page = Gtk.Label(label="notes")
        frame.add_tool("notes", page, title="Notes", side="right", order=5)
        self.assertEqual(["Notes"], titles(frame.right))
        self.assertTrue(frame.right.get_visible())
        self.assertIsNotNone(frame.lookup_action("tool-notes"))
        with self.assertRaises(ValueError):
            frame.add_tool("notes", Gtk.Label(label="again"))

    def test_a_pinned_tool_has_a_tab_that_cannot_be_dragged_away(self):
        frame = self.frame()
        page = Gtk.Label(label="pinned")
        frame.add_tool("pinned", page, title="Pinned", side="right", pinned=True)
        self.assertFalse(frame.right.get_tab_detachable(page))
        self.assertTrue(frame.right.get_tab_reorderable(page))
        self.assertIsNone(activate(frame, "tool-move", GLib.Variant.new_string("pinned|bottom")))
        self.assertEqual("right", frame.widgets.layout.side_of("pinned"))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DockWindowTests(FrameTestCase):
    def tear_out(self, frame, name):
        """What GTK does when a tab is dropped outside of the frame: the notebook asks for a window and moves the tab there."""
        page = frame.shell.page_of(name)
        notebook = page.get_ancestor(Gtk.Notebook)
        notebook.detach_tab(page)
        holder = notebook.emit("create-window", page)
        self.assertIsInstance(holder, Gtk.Notebook)
        holder.append_page(page, Gtk.Label(label=frame.widgets.layout.widget(name).title))
        return holder

    def test_a_tab_dragged_out_gets_a_window_and_closing_it_gives_the_tab_back_to_its_side(self):
        frame = self.frame()
        page = frame.shell.page_of("tests")
        self.tear_out(frame, "tests")
        self.assertEqual(1, len(frame.shell.windows()))
        self.assertEqual("window", frame.widgets.layout.side_of("tests"))
        self.assertNotIn("Tests", titles(frame.bottom))
        frame.shell.windows()[0].emit("close-request")
        self.assertEqual("bottom", frame.widgets.layout.side_of("tests"))
        self.assertEqual(BOTTOM, titles(frame.bottom), "the tab is back in its old place")
        self.assertGreaterEqual(frame.bottom.page_num(page), 0)
        self.assertEqual([], frame.shell.windows())

    def test_the_tab_menu_of_a_tool_window_runs_the_actions_of_the_frame(self):
        frame = self.frame()
        self.tear_out(frame, "tests")
        window = frame.shell.windows()[0]
        self.assertTrue(window.activate_action("win.tool-hide", GLib.Variant.new_string("tests")))
        self.assertFalse(frame.widgets.is_shown("tests"))
        self.assertTrue(pump_until(lambda: not frame.shell.windows(), timeout=5), "the window of a hidden tool goes")

    def test_a_tab_that_came_from_the_right_goes_back_to_the_right(self):
        frame = self.frame()
        frame.widgets.place("problems", "right")
        self.tear_out(frame, "problems")
        frame.shell.windows()[0].emit("close-request")
        self.assertEqual(["Problems"], titles(frame.right))

    def test_the_window_closes_by_itself_when_its_last_tab_goes_back_to_the_frame(self):
        frame = self.frame()
        self.tear_out(frame, "tests")
        self.assertEqual(1, len(frame.shell.windows()))
        frame.widgets.back("tests")
        self.assertTrue(pump_until(lambda: not frame.shell.windows(), timeout=5), "an empty window stays open")
        self.assertEqual(BOTTOM, titles(frame.bottom))

    def test_a_tool_the_program_puts_in_a_window_gets_one(self):
        frame = self.frame()
        frame.widgets.move("tests", "window")
        self.assertEqual(1, len(frame.shell.windows()))
        holder = frame.shell.container_of("tests")
        self.assertIsNotNone(holder)
        self.assertEqual(1, holder.get_n_pages())
        frame.show_tool("tests")  # it comes to the front of its window
        self.assertTrue(frame.tool_on_top("tests"))
        frame.shell.windows()[0].emit("close-request")
        self.assertEqual("bottom", frame.widgets.layout.side_of("tests"))

    def test_closing_the_frame_gives_the_tabs_of_its_windows_back(self):
        frame = self.frame()
        self.tear_out(frame, "tests")
        frame.close()
        self.assertEqual([], frame.shell.windows())
        self.assertEqual("bottom", frame.widgets.layout.side_of("tests"))

    def test_restore_panels_brings_every_tool_back_to_its_side_and_place(self):
        frame = self.frame()
        frame.widgets.place("git", "bottom")        # the Git tool was left, and is in the wrong place now
        frame.widgets.place("files", "right")
        frame.hide_tool("run")
        activate(frame, "panel-bottom")
        self.tear_out(frame, "tests")
        frame.restore_panels()
        self.assertEqual([], frame.shell.windows())
        self.assertEqual(LEFT, titles(frame.left), "Structure, History and Git belong to the left panel")
        self.assertEqual(BOTTOM, titles(frame.bottom))
        self.assertEqual([], titles(frame.right))
        self.assertTrue(frame.bottom.get_visible())
        self.assertEqual("panels restored to the default layout", frame.status.get_text())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DockKeptTests(FrameTestCase):
    def test_the_layout_comes_back_in_the_next_frame(self):
        first = self.frame()
        first.widgets.place("problems", "right")
        first.hide_tool("run")
        first.show_tool("search")
        activate(first, "panel-left")
        first.close()
        second = self.frame()
        self.assertEqual(["Problems"], titles(second.right))
        self.assertTrue(second.right.get_visible())
        self.assertNotIn("Run", titles(second.left))
        self.assertFalse(second.left.get_visible(), "the left panel was closed")
        self.assertEqual("Search", on_top(second.bottom))
        self.assertFalse(second.widgets.is_shown("run"))
        second.show_tool("run")
        self.assertEqual(LEFT, titles(second.left), "a hidden tool comes back in its place")

    def test_a_tool_in_a_window_is_not_reopened_as_a_window_in_the_next_frame(self):
        first = self.frame()
        page = first.shell.page_of("tests")
        notebook = page.get_ancestor(Gtk.Notebook)
        notebook.detach_tab(page)
        holder = notebook.emit("create-window", page)
        holder.append_page(page, Gtk.Label(label="Tests"))
        first.close()
        second = self.frame()
        self.assertEqual([], second.shell.windows())
        self.assertIn("Tests", titles(second.bottom))


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class DockMouseTests(FrameTestCase):
    """Real drags: the mouse takes a tab, and what is on the screen while it is held and after it is let go is checked."""

    def drag_tab(self, frame, name, target, while_dragging=None):
        """Drags the tab of a tool to a point of the frame (coordinates in the frame's window)."""
        pump_until(lambda: False, timeout=0.6)  # the layout settles: the tab is where its bounds say
        page = frame.shell.page_of(name)
        notebook = page.get_ancestor(Gtk.Notebook)
        start = center_in(notebook.get_tab_label(page), frame)
        self.assertIsNotNone(x11_origin(frame), "the window of the frame is not on the X server")
        self.assertTrue(drag_with_mouse(frame, start, target, while_dragging))

    def zones(self, frame):
        return {side: zone.get_visible() for side, zone in frame.shell.zones.items()}

    def test_a_tab_dragged_over_the_frame_shows_a_strip_on_the_empty_side_and_lands_there(self):
        frame = self.frame()
        seen = {}
        width, height = frame.get_width(), frame.get_height()
        self.drag_tab(frame, "problems", (width - 60, height // 2), lambda: seen.update(self.zones(frame)))
        self.assertEqual({"left": False, "bottom": False, "right": True}, seen,
                         "while the tab is dragged only the side without a tab bar shows its strip")
        self.assertEqual({"left": False, "bottom": False, "right": False}, self.zones(frame), "the strips go with the drop")
        self.assertEqual("right", frame.widgets.layout.side_of("problems"))
        self.assertEqual(["Problems"], titles(frame.right))
        self.assertTrue(frame.right.get_visible())
        self.assertNotIn("Problems", titles(frame.bottom))
        self.assertTrue(frame.tool_on_top("problems"))

    def test_a_tab_dropped_next_to_the_strip_changes_nothing_and_the_strips_go(self):
        frame = self.frame()
        seen = {}
        self.drag_tab(frame, "problems", (500, 300), lambda: seen.update(self.zones(frame)))  # over the editor
        self.assertTrue(seen["right"])
        self.assertEqual({"left": False, "bottom": False, "right": False}, self.zones(frame))
        self.assertEqual("bottom", frame.widgets.layout.side_of("problems"))
        self.assertIn("Problems", titles(frame.bottom))

    def test_every_side_that_is_closed_shows_its_strip(self):
        frame = self.frame()
        activate(frame, "panel-left")
        activate(frame, "panel-bottom")
        frame.widgets.place("problems", "right")
        seen = {}
        self.drag_tab(frame, "problems", (frame.get_width() // 2, 300), lambda: seen.update(self.zones(frame)))
        self.assertEqual({"left": True, "bottom": True, "right": False}, seen)

    def test_a_tab_dragged_to_a_closed_side_opens_it_and_shows_the_tab(self):
        frame = self.frame()
        activate(frame, "panel-left")
        self.assertFalse(frame.left.get_visible())
        self.drag_tab(frame, "problems", (60, frame.get_height() // 2))
        self.assertEqual("left", frame.widgets.layout.side_of("problems"))
        self.assertTrue(frame.left.get_visible())
        self.assertTrue(frame.tool_on_top("problems"))

    def test_a_tab_dropped_on_the_page_of_an_open_side_goes_to_the_end_of_that_side(self):
        frame = self.frame()
        self.drag_tab(frame, "problems", (150, frame.get_height() // 2))
        self.assertEqual("left", frame.widgets.layout.side_of("problems"))
        self.assertEqual(LEFT + ["Problems"], titles(frame.left))

    def test_a_right_click_on_a_tab_opens_its_menu(self):
        frame = self.frame()
        pump_until(lambda: False, timeout=0.6)
        label = frame.bottom.get_tab_label(frame.shell.page_of("problems"))
        x, y = center_in(label, frame)
        origin = x11_origin(frame)
        self.assertIsNotNone(origin)
        import subprocess

        xid, left, top = origin
        subprocess.run(["xdotool", "windowfocus", str(xid)], check=False)
        subprocess.run(["xdotool", "mousemove", str(left + x), str(top + y), "click", "3"], check=False)

        def popover():
            return next((w for w in walk(frame.bottom) if isinstance(w, Gtk.PopoverMenu) and w.get_visible()), None)

        self.assertTrue(pump_until(lambda: popover() is not None, timeout=5), "the menu of the tab did not open")
        shown = labels_in(popover().get_menu_model())
        self.assertEqual(["Hide", "Move to the Left Panel", "Move to the Right Panel", "Open in a Window"], shown)
        # the items find their actions from where the menu is: an item runs as a click on it would
        self.assertTrue(popover().activate_action("win.tool-hide", GLib.Variant.new_string("problems")))
        self.assertFalse(frame.widgets.is_shown("problems"))
        subprocess.run(["xdotool", "key", "Escape"], check=False)
        self.assertTrue(pump_until(lambda: not any(isinstance(w, Gtk.PopoverMenu) for w in walk(frame.bottom)), timeout=5),
                        "a closed menu stays on the notebook")

    def test_a_tab_dragged_to_a_tab_bar_is_taken_by_it_and_the_layout_follows(self):
        frame = self.frame()
        target = center_in(frame.left.get_tab_label(frame.shell.page_of("run")), frame)
        self.drag_tab(frame, "problems", target)
        self.assertEqual("left", frame.widgets.layout.side_of("problems"))
        self.assertIn("Problems", titles(frame.left))
        self.assertNotIn("Problems", titles(frame.bottom))

    def test_the_tab_of_an_editor_shows_no_strip(self):
        first = write(self.folder, "a.txt", "alpha\n")
        second = write(self.folder, "b.txt", "beta\n")
        frame = self.frame([first, second])
        pump_until(lambda: False, timeout=0.8)
        seen = {}
        page = frame.area.current_page()
        notebook = page.get_ancestor(Gtk.Notebook)
        notebook.set_tab_detachable(page, True)  # so the tab is dragged as a tab (GTK drags only detachable tabs)
        drags = []  # every tab drag that enters the frame
        motion = Gtk.DropControllerMotion()
        motion.connect("enter", lambda c, x, y: drags.append(c.get_drop().get_formats().contain_gtype(Gtk.NotebookPage)))
        frame.get_child().add_controller(motion)
        start = center_in(notebook.get_tab_label(page), frame)
        self.assertTrue(drag_with_mouse(frame, start, (frame.get_width() - 60, frame.get_height() // 2),
                                        lambda: seen.update(self.zones(frame))))
        self.assertIn(True, drags, "the tab of the editor was dragged: this test would prove nothing otherwise")
        self.assertEqual({"left": False, "bottom": False, "right": False}, seen, "an editor is no tool")
        self.assertEqual({"left": False, "bottom": False, "right": False}, self.zones(frame))

    def test_a_tab_dragged_out_of_a_tool_window_back_to_the_frame_lands_on_the_strip(self):
        frame = self.frame()
        page = frame.shell.page_of("problems")
        notebook = page.get_ancestor(Gtk.Notebook)
        notebook.detach_tab(page)
        holder = notebook.emit("create-window", page)
        holder.append_page(page, Gtk.Label(label="Problems"))
        self.assertEqual("window", frame.widgets.layout.side_of("problems"))
        self.assertTrue(pump_until(lambda: frame.shell.windows()[0].get_surface() is not None, timeout=5))
        window = frame.shell.windows()[0]
        # the mouse takes the tab in the window of the tools: the strips of the frame show, and the drop is taken
        tab = holder.get_tab_label(page)
        found, bounds = tab.compute_bounds(window)
        self.assertTrue(found)
        origin = x11_origin(window)
        self.assertIsNotNone(origin)
        frame_origin = x11_origin(frame)
        seen = {}
        import subprocess

        xid, left, top = origin
        subprocess.run(["xdotool", "windowfocus", str(xid)], check=False)
        pump_until(lambda: False, timeout=0.3)
        start_x = left + int(bounds.get_x() + bounds.get_width() / 2)
        start_y = top + int(bounds.get_y() + bounds.get_height() / 2)
        target_x = frame_origin[1] + frame.get_width() - 60
        target_y = frame_origin[2] + frame.get_height() // 2
        subprocess.run(["xdotool", "mousemove", str(start_x), str(start_y)], check=False)
        pump_until(lambda: False, timeout=0.2)
        subprocess.run(["xdotool", "mousedown", "1"], check=False)
        pump_until(lambda: False, timeout=0.2)
        for step in range(1, 31):
            subprocess.run(["xdotool", "mousemove", str(start_x + (target_x - start_x) * step // 30),
                            str(start_y + (target_y - start_y) * step // 30)], check=False)
            pump_until(lambda: False, timeout=0.04)
        pump_until(lambda: False, timeout=0.3)
        seen.update(self.zones(frame))
        subprocess.run(["xdotool", "mouseup", "1"], check=False)
        pump_until(lambda: False, timeout=0.8)
        self.assertTrue(seen["right"], "the strip shows for a tab that is dragged from a window of the tools")
        self.assertEqual("right", frame.widgets.layout.side_of("problems"))
        self.assertEqual(["Problems"], titles(frame.right))


if __name__ == "__main__":
    unittest.main()
