"""Open beside, driven with a real pointer (xdotool): the entries "Open Definition of X Beside" and "Open <file> Beside" of the right-click
menu of the editor and the middle click (the "Open Beside" button of the documentation toast is looked at in test_ui_frame_toasts.py),
and what they do to the editor area.

What has to hold: the place is shown in the pane next to the one the mouse was in (the area is split to the right when it has one pane),
whether or not its file is open already (a file that is open in the pane in use, or in another one, gets a second editor in that pane,
and the editor it was left from stays as it was); the pane that a press or the keyboard focus comes to is the one in use whatever button
is pressed; an image, a folder or a file that does not open makes no empty pane; and closing a pane lets go of its tabs, so that opening
their files again works and the keyboard goes to the editor that is shown.

The menu entries are made by ``ogmkdev/frame/things.py``, the area by ``ogmkdev/frame/editors.py``, and ``Frame.open_beside`` is in
``ogmkdev/frame/navigation.py``. Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are
skipped.
"""

import base64
import os
import shutil
import unittest
from unittest import mock

from tests.frame_support import (GTK_AVAILABLE, SKIP_REASON, FrameTestCase, click_mouse, editor_point, move_mouse, pump_until, send_keys,
                                 walk, write)
from tests.test_ui_frame_pointer import CART, HTML, ORDER, PAGE, USE
from tests.test_ui_frame_toasts import glide, screen_point, xdotool

if GTK_AVAILABLE:
    from gi.repository import Gtk  # noqa: E402

LOCAL = """<?php

class Local
{
}

$local = new Local();
"""
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
BESIDE_CART = "Open Definition of Cart Beside"


def base(path):
    return os.path.basename(path)


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class BesideTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.cart = write(self.folder, "src/Cart.php", CART)
        self.order = write(self.folder, "src/Order.php", ORDER)
        self.use = write(self.folder, "use.php", USE)
        self.page = write(self.folder, "page.php", PAGE)
        self.html = write(self.folder, "index.html", HTML)
        self.css = write(self.folder, "style.css", "body { margin: 0; }\n")
        self.local = write(self.folder, "local.php", LOCAL)
        self.logo = os.path.join(self.folder, "logo.png")
        with open(self.logo, "wb") as handle:
            handle.write(PIXEL)
        write(self.folder, "composer.json", "{}\n")

    # ------------------------------------------------------------------------------------------------------------ helpers

    def open(self, path, files=None):
        """A frame with the project's files open (the ones of ``files``, by default all of them), the index built, and ``path`` the
        editor that has the focus."""
        frame = self.frame(files or [self.cart, self.order, self.use, self.page, self.html])
        self.wait_for_index(frame, "Shop\\Cart", "Shop\\Order", "Local")
        self.focus(frame, path)
        pump_until(lambda: False, timeout=0.6)
        return frame

    def point(self, frame, path, line, marker, offset=1):
        with open(path, encoding="utf-8") as handle:
            text = handle.read().split("\n")[line - 1]
        point = editor_point(frame, path, line, text.index(marker) + offset)
        self.assertIsNotNone(point, f"no character of {marker!r} on line {line} of {base(path)}")
        return point

    def pane(self, frame, index):
        """What a pane shows: the names of its tabs, and the name of the tab that is shown (None for a pane without tabs)."""
        notebook = frame.area.panes[index]
        names = [base(frame.area.pages.get(notebook.get_nth_page(at)) or "?") for at in range(notebook.get_n_pages())]
        shown = notebook.get_current_page()
        return names, (names[shown] if names else None)

    def layout(self, frame):
        return [self.pane(frame, index) for index in range(len(frame.area.panes))]

    def active(self, frame):
        return frame.area.panes.index(frame.area.active)

    def focus_pane(self, frame):
        """The index of the pane that the keyboard focus of the window is in, None when it is in none."""
        widget = frame.get_focus()
        while widget is not None:
            if widget in frame.area.panes:
                return frame.area.panes.index(widget)
            widget = widget.get_parent()
        return None

    def right_click(self, frame, path, line, marker, offset=2):
        """A real right click on a text of a file: the context menu is up."""
        point = self.point(frame, path, line, marker, offset)
        self.assertTrue(move_mouse(frame, point))
        pump_until(lambda: False, timeout=0.8)  # the index is asked what is under the mouse
        self.assertTrue(click_mouse(frame, point, button=3))
        self.assertTrue(pump_until(lambda: frame._context_popover.get_mapped(), timeout=5), "the context menu is up")
        pump_until(lambda: False, timeout=0.5)

    def entries(self, frame):
        return [widget.get_label() for widget in walk(frame._context_popover) if isinstance(widget, Gtk.Label)]

    def choose(self, frame, text):
        """A real click on an entry of the context menu."""
        label = next((widget for widget in walk(frame._context_popover)
                      if isinstance(widget, Gtk.Label) and widget.get_label() == text), None)
        self.assertIsNotNone(label, f"no entry {text!r}: {self.entries(frame)}")
        glide(screen_point(label, label.get_width() / 2, label.get_height() / 2), steps=8)
        xdotool("click", 1)
        pump_until(lambda: False, timeout=0.8)

    def two_panes(self, frame, left, right):
        """The area split in two, ``left`` shown in the first pane and ``right`` in the second, which is the active one."""
        frame.open_file(left)
        frame.area.split_right()
        frame.open_file(right)
        self.assertTrue(pump_until(lambda: self.pane(frame, 1)[1] == base(right), timeout=5))
        pump_until(lambda: False, timeout=0.5)

    def wait_for_pane(self, frame, index, name, timeout=8):
        self.assertTrue(pump_until(lambda: len(frame.area.panes) > index and self.pane(frame, index)[1] == name, timeout=timeout),
                        f"pane {index} does not show {name}: {self.layout(frame)}")

    # ----------------------------------------------------------------------------------------- the context menu of a word

    def test_a_definition_in_a_file_that_is_not_open_is_shown_in_a_new_pane_beside(self):
        frame = self.open(self.use, files=[self.use])
        self.right_click(frame, self.use, 5, "Cart")
        self.assertIn(BESIDE_CART, self.entries(frame))
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        self.assertEqual([(["use.php"], "use.php"), (["Cart.php"], "Cart.php")], self.layout(frame))
        self.assertEqual(1, self.active(frame), "the pane that shows it is the one in use")
        self.assertEqual(1, self.focus_pane(frame), "and the keyboard is in its editor")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 5, timeout=5), "at the line of the class")
        self.assertEqual(self.cart, frame.editors.status()["path"])

    def test_a_definition_in_a_file_that_is_open_in_the_pane_in_use_is_shown_beside_too(self):
        """The case that left an empty pane: the file of the definition has a tab in the pane the click is in."""
        frame = self.open(self.use)
        tabs = ["Cart.php", "Order.php", "use.php", "page.php", "index.html"]
        self.assertEqual([(tabs, "use.php")], self.layout(frame))
        self.right_click(frame, self.use, 5, "Cart")
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        self.assertEqual([(tabs, "use.php"), (["Cart.php"], "Cart.php")], self.layout(frame),
                         "the pane the click was in shows what it showed, and the pane beside shows the file")
        self.assertEqual(1, self.active(frame))
        self.assertEqual(1, self.focus_pane(frame))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 5, timeout=5))
        self.assertEqual(self.cart, frame.editors.status()["path"])

    def test_a_definition_in_the_same_file_is_shown_beside(self):
        frame = self.open(self.local, files=[self.local])
        self.right_click(frame, self.local, 7, "Local")
        self.choose(frame, "Open Definition of Local Beside")
        self.wait_for_pane(frame, 1, "local.php")
        self.assertEqual([(["local.php"], "local.php"), (["local.php"], "local.php")], self.layout(frame))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 3, timeout=5), "the beside editor is at the class")
        self.assertEqual(1, self.focus_pane(frame))

    def test_the_two_editors_of_a_file_show_one_text_and_closing_one_keeps_the_text(self):
        frame = self.open(self.use)
        self.right_click(frame, self.use, 5, "Cart")
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        before = frame.editors.text(self.cart)
        send_keys(frame, "z")  # typed into the editor that has the keyboard: the one beside
        self.assertTrue(pump_until(lambda: frame.editors.text(self.cart) != before, timeout=5), "the key went into the editor beside")
        typed = frame.editors.text(self.cart)
        self.assertIn("zCart", typed)
        frame.area._close_page(frame.area.panes[1].get_nth_page(0))  # the second editor goes
        self.assertTrue(pump_until(lambda: len(frame.area.panes) == 1, timeout=5), "the pane without a tab goes with it")
        self.assertEqual(typed, frame.editors.text(self.cart), "the text is the one that both editors showed")
        self.assertIn("Cart.php", self.pane(frame, 0)[0], "and the first editor of the file is still there")

    def test_a_file_that_the_pane_beside_shows_already_is_only_shown(self):
        frame = self.open(self.use, files=[self.use, self.cart])
        frame.area.split_right()
        frame.open_file(self.order)
        frame.open_file(self.cart, pane=frame.area.panes[1])  # the second editor of Cart.php, in the right pane
        pump_until(lambda: False, timeout=0.8)  # the focus that its tab asks for is given
        self.focus(frame, self.use)
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual([(["use.php", "Cart.php"], "use.php"), (["Order.php", "Cart.php"], "Cart.php")], self.layout(frame))
        pages = len(frame.area.pages)
        frame.area.panes[1].set_current_page(0)  # Order.php is what the right pane shows
        self.right_click(frame, self.use, 5, "Cart")
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        self.assertEqual(pages, len(frame.area.pages), "no third editor of the file was made")
        self.assertEqual([(["use.php", "Cart.php"], "use.php"), (["Order.php", "Cart.php"], "Cart.php")], self.layout(frame))

    def test_a_pane_that_the_area_has_is_used_and_no_pane_is_added(self):
        frame = self.open(self.use)
        self.right_click(frame, self.use, 5, "Cart")
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        self.focus(frame, self.use)
        pump_until(lambda: False, timeout=0.6)
        self.right_click(frame, self.use, 6, "total")
        self.choose(frame, "Open Definition of total Beside")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") in (self.cart, self.order), timeout=8))
        self.assertEqual(2, len(frame.area.panes), "no pane was added")
        self.assertEqual("use.php", self.pane(frame, 0)[1], "and the pane in use shows what it showed")

    # ------------------------------------------------------------------------------------------------- the pane in use

    def test_the_pane_that_is_right_clicked_in_is_the_one_the_place_is_opened_beside(self):
        """The area had put the right pane in use (the file there was opened last); the right click is in the left editor."""
        frame = self.open(self.use, files=[self.use, self.cart])
        self.two_panes(frame, self.use, self.order)
        self.assertEqual(1, self.active(frame))
        self.right_click(frame, self.use, 5, "Cart")
        self.assertEqual(0, self.active(frame), "the right click made the pane it is in the one in use")
        self.choose(frame, BESIDE_CART)
        self.wait_for_pane(frame, 1, "Cart.php")
        self.assertEqual([(["use.php", "Cart.php"], "use.php"), (["Order.php", "Cart.php"], "Cart.php")], self.layout(frame),
                         "it was opened beside the pane the click was in, not in it")

    def test_a_press_with_any_button_makes_the_pane_it_is_in_the_one_in_use(self):
        frame = self.open(self.use, files=[self.use])
        self.two_panes(frame, self.use, self.order)
        point = self.point(frame, self.use, 6, "echo", 2)  # a text nothing leads from: a click only puts the cursor there
        for button in (1, 3):
            frame.area.active = frame.area.panes[1]
            self.assertTrue(click_mouse(frame, point, button=button))
            self.assertEqual(0, self.active(frame), f"a press of button {button} in the left pane")
            if button == 3:
                frame._context_popover.popdown()
                pump_until(lambda: not frame._context_popover.get_mapped(), timeout=3)

    def test_the_keyboard_focus_coming_into_a_pane_makes_it_the_one_in_use(self):
        frame = self.open(self.use, files=[self.use])
        self.two_panes(frame, self.use, self.order)
        frame.area.active = frame.area.panes[1]
        frame.editors.focus(frame.area.panes[0].get_nth_page(0))  # as the Tab key or a command moves it
        self.assertTrue(pump_until(lambda: self.active(frame) == 0, timeout=3), "the area follows the focus")

    def test_a_middle_click_opens_beside_the_pane_it_is_made_in(self):
        frame = self.open(self.use, files=[self.use, self.cart])
        self.two_panes(frame, self.use, self.order)
        point = self.point(frame, self.use, 5, "Cart", 2)
        move_mouse(frame, point)
        self.assertTrue(pump_until(lambda: (frame.editors.pointer_state(self.use) or {}).get("marks") == [(5, 13, 17)], timeout=5),
                        "the word is underlined: a middle click on it is taken")
        self.assertTrue(click_mouse(frame, point, button=2))
        self.wait_for_pane(frame, 1, "Cart.php")
        self.assertEqual([(["use.php", "Cart.php"], "use.php"), (["Order.php", "Cart.php"], "Cart.php")], self.layout(frame))
        self.assertEqual(1, self.active(frame))
        self.assertEqual(USE, frame.editors.text(self.use), "the primary selection was not pasted")

    def test_a_file_named_in_a_text_is_opened_beside_from_the_context_menu(self):
        frame = self.open(self.page, files=[self.page, self.css])
        self.right_click(frame, self.page, 4, "style", 1)
        self.choose(frame, "Open style.css Beside")
        self.wait_for_pane(frame, 1, "style.css")
        self.assertEqual([(["page.php", "style.css"], "page.php"), (["style.css"], "style.css")], self.layout(frame))
        self.assertEqual(1, self.active(frame))

    # ---------------------------------------------------------------------------- what makes no pane, and what goes with one

    def test_an_image_is_shown_in_the_preview_and_makes_no_pane(self):
        frame = self.open(self.use, files=[self.use])
        with mock.patch.object(frame.area, "beside") as beside:
            frame.open_beside(self.logo)
        beside.assert_not_called()  # the area was not even split for it, to be closed again
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual(1, len(frame.area.panes), "no empty pane for what no editor shows")
        self.assertIn("preview of", frame.status.get_text())

    def test_a_folder_makes_no_pane(self):
        frame = self.open(self.use, files=[self.use])
        with mock.patch.object(frame.area, "beside") as beside:
            frame.open_beside(os.path.join(self.folder, "src"))
        beside.assert_not_called()
        self.assertEqual(1, len(frame.area.panes))
        self.assertIn("is a folder", frame.status.get_text())

    def test_a_file_that_does_not_open_leaves_no_empty_pane(self):
        frame = self.open(self.use, files=[self.use])
        with mock.patch.object(frame.editors, "add", return_value=False):
            frame.open_beside(self.order)
        self.assertEqual(1, len(frame.area.panes), "the pane that was made for it went again")
        self.assertEqual([(["use.php"], "use.php")], self.layout(frame))
        self.assertEqual(0, self.active(frame))
        self.assertIn("could not open", frame.status.get_text())

    def test_closing_a_pane_moves_its_tabs_to_the_neighbour_and_the_keyboard_goes_to_the_editor_that_is_shown(self):
        frame = self.open(self.use, files=[self.use])
        frame.open_beside(self.order)
        self.wait_for_pane(frame, 1, "Order.php")
        frame.close_active_pane()
        self.assertEqual(1, len(frame.area.panes))
        self.assertEqual((["use.php", "Order.php"], "use.php"), self.pane(frame, 0),
                         "its tab went to the pane that stays, which shows what it showed")
        self.assertIn(self.order, frame.editors.files(), "with its editor: the file is still open")
        self.assertIs(frame.area.panes[0], frame.area.active)
        self.assertTrue(pump_until(lambda: self.focus_pane(frame) == 0, timeout=5), "the keyboard is in the pane that stays")
        before = frame.editors.text(self.use)
        send_keys(frame, "q")
        self.assertTrue(pump_until(lambda: frame.editors.text(self.use) != before, timeout=5), "a key goes into the editor that is shown")
        pages = len(frame.area.pages)
        frame.open_file(self.order)  # it is the tab that is there: no second one is made
        self.assertEqual((["use.php", "Order.php"], "Order.php"), self.pane(frame, 0))
        self.assertEqual(pages, len(frame.area.pages))

    def test_a_pane_with_several_tabs_gives_all_of_them_to_the_neighbour_as_they_are(self):
        frame = self.open(self.use, files=[self.use])
        frame.area.split_right()
        for path in (self.order, self.cart, self.css):
            frame.open_file(path)
        self.wait_for_pane(frame, 1, "style.css")
        frame.area.panes[1].set_current_page(1)  # Cart.php is what the pane shows
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == self.cart, timeout=5))
        pages = {path: page for page, path in frame.area.pages.items()}
        labels = {path: frame.area.labels[page].get_text() for path, page in pages.items()}
        stripes = {path: frame.area.languages[page] for path, page in pages.items()}
        frame.close_active_pane()
        self.assertEqual(1, len(frame.area.panes))
        self.assertEqual((["use.php", "Order.php", "Cart.php", "style.css"], "use.php"), self.pane(frame, 0))
        for path, page in pages.items():
            self.assertIs(page, next(p for p, known in frame.area.pages.items() if known == path), f"the page of {base(path)} is the same")
            self.assertEqual(labels[path], frame.area.labels[page].get_text())
            self.assertEqual(stripes[path], frame.area.languages[page], f"{base(path)} keeps the colour of its language")

    def test_the_neighbour_is_the_pane_that_takes_the_place(self):
        """Three panes, the third below the second: closing the third gives its tabs to the second, not to the first."""
        frame = self.open(self.use, files=[self.use])
        area = frame.area
        area.split_right()
        frame.open_file(self.order)
        area.split_down()
        frame.open_file(self.cart)
        self.wait_for_pane(frame, 2, "Cart.php")
        self.assertEqual(3, len(area.panes))
        area.close_active_pane()
        self.assertEqual(2, len(area.panes))
        self.assertEqual((["use.php"], "use.php"), self.pane(frame, 0), "the first pane is as it was")
        self.assertEqual((["Order.php", "Cart.php"], "Order.php"), self.pane(frame, 1), "the second one has the tab of the third")
        self.assertIs(area.panes[1], area.active)

    def test_the_text_that_was_typed_into_a_tab_of_a_closed_pane_is_still_there(self):
        frame = self.open(self.use, files=[self.use])
        frame.open_beside(self.order)
        self.wait_for_pane(frame, 1, "Order.php")
        send_keys(frame, "z")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("modified"), timeout=5), "typed into the editor beside")
        typed = frame.editors.text(self.order)
        frame.close_active_pane()
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual(typed, frame.editors.text(self.order), "the editor of the tab went along with its text")
        self.assertEqual("Order.php", self.pane(frame, 0)[0][-1])

    def test_opening_beside_again_after_the_pane_was_closed_works(self):
        frame = self.open(self.use)
        for _ in range(2):
            self.right_click(frame, self.use, 5, "Cart")
            self.choose(frame, BESIDE_CART)
            self.wait_for_pane(frame, 1, "Cart.php")
            self.assertEqual(2, len(frame.area.panes))
            frame.close_active_pane()
            self.assertEqual(1, len(frame.area.panes))
            self.focus(frame, self.use)
            pump_until(lambda: False, timeout=0.6)

    # ---------------------------------------------------------------------------------------------------- the area

    def test_beside_is_the_next_pane_and_the_first_comes_after_the_last(self):
        frame = self.open(self.use, files=[self.use])
        area = frame.area
        first = area.panes[0]
        second = area.beside()  # one pane: the area is split
        self.assertEqual(2, len(area.panes))
        self.assertIs(second, area.panes[1])
        self.assertIs(second, area.active, "the pane that was made is the one in use")
        third = area.split(Gtk.Orientation.HORIZONTAL)
        self.assertEqual(3, len(area.panes))
        self.assertIs(first, area.beside(), "after the last comes the first")
        area.active = first
        self.assertIs(second, area.beside())
        area.active = second
        self.assertIs(third, area.beside())
        self.assertIs(second, area.active, "beside does not move the pane in use: opening there does")


if __name__ == "__main__":
    unittest.main()
