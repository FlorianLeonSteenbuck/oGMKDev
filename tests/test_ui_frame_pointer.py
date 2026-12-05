"""The mouse in the Howl editors of the frame, driven with a real pointer (xdotool): what the index knows, or the text names as a file,
is underlined while the mouse is on it; Ctrl+click goes to it, a middle click opens it beside; the gestures that make carets stay the
editor's own, and the context menu brings the entries of the things under the mouse.

The things are in ``ogmkdev/frame/things.py``, the answer to the mouse in ``ogmkdev/frame/pointer.py``; the unit tests of those
need no window (test_frame_pointer.py). The Howl side has its own specs (howl/spec/ui/pointer_spec.moon). These tests prove that
the mouse, the editor, the frame and the index work together.

Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are skipped.
"""

import os
import shutil
import unittest

from tests.frame_support import (GTK_AVAILABLE, SKIP_REASON, FrameTestCase, click_mouse, editor_point, move_mouse, pump_until,
                                 write)
from tests.test_ui_frame_menus import flatten

CART = """<?php

namespace Shop;

class Cart
{
    public function total(): float
    {
        return 0.0;
    }
}
"""
ORDER = """<?php

namespace Shop;

class Order
{
    public function total(): float
    {
        return 1.0;
    }
}
"""
USE = """<?php

use Shop\\Cart;

$cart = new Cart();
echo $cart->total();
echo $cart;
"""
PAGE = """<!DOCTYPE html>
<html>
<head>
<?php echo file_get_contents(__DIR__ . "/style.css"); ?>
<?php echo file_get_contents(__DIR__ . "/gone.css"); ?>
</head>
</html>
"""
HTML = """<!DOCTYPE html>
<html>
<head>
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="gone.css">
</head>
<body>
<a href="#box">box</a>
<div id="box">hello</div>
</body>
</html>
"""


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class PointerTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.cart = write(self.folder, "src/Cart.php", CART)
        self.order = write(self.folder, "src/Order.php", ORDER)
        self.use = write(self.folder, "use.php", USE)
        self.page = write(self.folder, "page.php", PAGE)
        self.html = write(self.folder, "index.html", HTML)
        self.css = write(self.folder, "style.css", "body { margin: 0; }\n")
        write(self.folder, "composer.json", "{}\n")

    def open(self, path, *others):
        """A frame with the project's files, the index built, and ``path`` the editor that has the focus."""
        frame = self.frame([self.cart, self.order, self.use, self.page, self.html])
        self.wait_for_index(frame, "Shop\\Cart", "Shop\\Order")
        self.focus(frame, path)
        pump_until(lambda: False, timeout=0.6)
        return frame

    def point(self, frame, path, line, marker, offset=1):
        """The point of the window over the text ``marker`` (``offset`` characters in) on a line of the file."""
        with open(path, encoding="utf-8") as handle:
            text = handle.read().split("\n")[line - 1]
        point = editor_point(frame, path, line, text.index(marker) + offset)
        self.assertIsNotNone(point, f"no character of {marker!r} on line {line} of {os.path.basename(path)}")
        return point

    def state(self, frame, path):
        return frame.editors.pointer_state(path)

    def wait_for_marks(self, frame, path, marks):
        self.assertTrue(pump_until(lambda: (self.state(frame, path) or {}).get("marks") == marks, timeout=5),
                        f"the marks are {self.state(frame, path)}, not {marks}")

    def wait_for_no_marks(self, frame, path):
        self.assertTrue(pump_until(lambda: self.state(frame, path) is None, timeout=5),
                        f"the marks are {self.state(frame, path)}, not none")

    def wait_for_file(self, frame, path):
        self.assertTrue(pump_until(lambda: frame.area.current_path() == path, timeout=10),
                        f"{frame.area.current_path()} is open, not {path}")

    # ------------------------------------------------------------------------------------------------- the underline

    def test_a_word_the_index_knows_is_underlined_while_the_mouse_is_on_it(self):
        frame = self.open(self.use)
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2)))
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])
        state = self.state(frame, self.use)
        self.assertEqual("pointer", state["cursor"], "the mouse shows a hand over what can be followed")
        self.assertIn("ctrl_click", state["verbs"])
        self.assertIn("middle_click", state["verbs"])
        self.assertNotIn("alt_click", state["verbs"], "the gestures that make carets are never taken")

    def test_the_underline_goes_when_the_mouse_moves_on(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2))
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])
        move_mouse(frame, self.point(frame, self.use, 5, "new", 1))  # a word the index does not know
        self.wait_for_no_marks(frame, self.use)

    def test_a_second_window_does_not_take_the_mouse_of_the_first(self):
        """The Howl library is one for the process: the events of the mouse of every window are in one queue, and a window takes
        the ones of its own files only."""
        from ogmkdev.frame.window import Frame
        frame = self.open(self.use)
        other_folder = os.path.join(self._directory.name, "other")
        os.makedirs(other_folder)
        other = Frame(self.app, other_folder, [write(other_folder, "other.php", "<?php\n")], "light", "blend")
        self._frames.append(other)
        other.present()
        self.assertTrue(pump_until(lambda: other.editors.status() is not None, timeout=40))
        other.set_visible(False)  # it lay over the first one: the mouse of the test reaches the first window
        frame._stop_pointers()  # the windows poll when the test says: the other one first
        self.focus(frame, self.use)
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2)))
        pump_until(lambda: False, timeout=0.6)  # the motion has reached Howl
        self.assertEqual(0, other.pointers.poll(), "the other window takes nothing of the mouse over the first one's file")
        self.assertGreater(frame.pointers.poll(), 0, "what the other window left is the first one's")
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])

    def test_a_word_the_index_does_not_know_is_not_underlined(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 6, "echo", 2))
        pump_until(lambda: False, timeout=0.6)
        self.assertIsNone(self.state(frame, self.use))

    def test_a_method_of_the_index_is_underlined_too(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 6, "total", 2))
        self.wait_for_marks(frame, self.use, [(6, 13, 18)])

    # ------------------------------------------------------------------------------------------------------ clicks

    def test_ctrl_click_goes_to_the_definition(self):
        frame = self.open(self.use)
        self.assertTrue(click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), modifiers=("ctrl",)))
        self.wait_for_file(frame, self.cart)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 5, timeout=5),
                        "the cursor is on the line of the class")

    def test_ctrl_click_works_without_a_hover_before_it_too(self):
        frame = self.open(self.use)
        frame._stop_pointers()  # no timer: no marks come before the click, the editor takes the Ctrl+click as its own
        self.assertTrue(click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), modifiers=("ctrl",)))
        frame.pointers.poll()
        self.wait_for_file(frame, self.cart)

    def test_a_plain_click_only_puts_the_cursor_there(self):
        frame = self.open(self.use)
        self.assertTrue(click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2)))
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual(self.use, frame.area.current_path())
        status = frame.editors.status()
        self.assertEqual((5, 14), (status["line"], status["column"]))

    def test_a_middle_click_opens_the_definition_beside(self):
        frame = self.open(self.use)
        before = len(frame.area.panes)
        self.assertTrue(click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), button=2))
        self.wait_for_file(frame, self.cart)
        self.assertEqual(before + 1, len(frame.area.panes), "the area was split for it")
        self.assertEqual(USE, frame.editors.text(self.use), "the primary selection was not pasted")

    def test_a_second_middle_click_uses_the_pane_that_is_there(self):
        frame = self.open(self.use)
        click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), button=2)
        self.wait_for_file(frame, self.cart)
        panes = len(frame.area.panes)
        self.focus(frame, self.use)
        pump_until(lambda: False, timeout=0.6)
        click_mouse(frame, self.point(frame, self.use, 6, "total", 2), button=2)
        self.assertTrue(pump_until(lambda: frame.editors.status().get("path") in (self.cart, self.use), timeout=5))
        self.assertEqual(panes, len(frame.area.panes), "no pane was added")

    def test_a_word_with_several_definitions_is_listed_by_ctrl_click(self):
        write(self.folder, "two.php", "<?php\n\n$a = new Shop\\Cart();\n$a->total();\n")
        two = os.path.join(self.folder, "two.php")
        frame = self.open(self.use)
        frame.open_file(two)
        self.focus(frame, two)
        pump_until(lambda: False, timeout=0.6)
        self.assertGreaterEqual(len(frame.index.definitions("total")), 2)
        self.assertTrue(click_mouse(frame, self.point(frame, two, 4, "total", 2), modifiers=("ctrl",)))
        self.assertTrue(pump_until(lambda: len(frame.search_store) >= 2, timeout=5), "the definitions were listed")
        self.assertEqual(two, frame.area.current_path(), "no file was opened: the choice is the user's")

    def test_the_gestures_that_make_carets_stay_the_editors_own(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2))
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])
        self.assertTrue(click_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), modifiers=("alt",)))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("carets") == 2, timeout=5),
                        "an Alt+click made a caret")
        self.assertEqual(self.use, frame.area.current_path(), "and went nowhere")

    # -------------------------------------------------------------------------------------------- files that are named

    def test_a_path_built_from_dir_is_underlined_and_opens_with_ctrl_click(self):
        frame = self.open(self.page)
        line = PAGE.split("\n")[3]
        start = line.index('"/style.css"') + 1
        stop = start + len('"/style.css"')
        move_mouse(frame, self.point(frame, self.page, 4, "style", 1))
        self.wait_for_marks(frame, self.page, [(4, start, stop)])
        self.assertTrue(click_mouse(frame, self.point(frame, self.page, 4, "style", 1), modifiers=("ctrl",)))
        self.wait_for_file(frame, self.css)

    def test_a_file_that_is_not_there_is_not_underlined_and_the_click_says_so(self):
        frame = self.open(self.page)
        move_mouse(frame, self.point(frame, self.page, 5, "gone", 1))
        pump_until(lambda: False, timeout=0.6)
        self.assertIsNone(self.state(frame, self.page))
        self.assertTrue(click_mouse(frame, self.point(frame, self.page, 5, "gone", 1), modifiers=("ctrl",)))
        self.assertTrue(pump_until(lambda: "is not a file" in frame.status.get_text(), timeout=5),
                        f"the status says {frame.status.get_text()!r}")
        self.assertEqual(self.page, frame.area.current_path())

    def test_a_reference_of_a_markup_file_is_underlined_and_opens_with_ctrl_click(self):
        frame = self.open(self.html)
        line = HTML.split("\n")[3]
        start = line.index("style.css") + 1
        move_mouse(frame, self.point(frame, self.html, 4, "style.css", 1))
        self.wait_for_marks(frame, self.html, [(4, start, start + len("style.css"))])
        self.assertTrue(click_mouse(frame, self.point(frame, self.html, 4, "style.css", 1), modifiers=("ctrl",)))
        self.wait_for_file(frame, self.css)

    def test_a_reference_to_an_id_goes_to_the_id(self):
        frame = self.open(self.html)
        self.assertTrue(pump_until(lambda: frame.index.definitions("box"), timeout=30), "the index knows the id")
        self.assertTrue(click_mouse(frame, self.point(frame, self.html, 8, "box", 1), modifiers=("ctrl",)))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 9, timeout=5),
                        "the cursor went to the line of the id")

    # -------------------------------------------------------------------------------------------------- context menu

    def test_the_context_menu_of_a_word_brings_the_entries_of_its_thing(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2))
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])
        things = frame.pointers.menu()
        labels = [label for _path, label, _action in flatten(frame.context_model("editor", things))]
        self.assertEqual(["Go to Definition of Cart", "Open Definition of Cart Beside", "Find Usages of Cart"], labels[:3])
        self.assertIn("Cut", labels, "the entries of the menu follow")

    def test_the_context_menu_off_a_word_has_only_its_own_entries(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 6, "echo", 2))
        pump_until(lambda: False, timeout=0.6)
        labels = [label for _path, label, _action in flatten(frame.context_model("editor", frame.pointers.menu()))]
        self.assertNotIn("Find Usages of echo", labels)
        self.assertEqual("Cut", labels[0])

    def test_find_usages_from_the_context_menu_lists_the_usages(self):
        frame = self.open(self.use)
        move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2))
        self.wait_for_marks(frame, self.use, [(5, 13, 17)])
        frame.context_model("editor", frame.pointers.menu())
        frame.lookup_action("pointer-find-usages").activate(None)
        self.assertTrue(pump_until(lambda: len(frame.search_store) >= 1, timeout=5), "the usages were listed")


if __name__ == "__main__":
    unittest.main()
