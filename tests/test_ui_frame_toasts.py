"""The documentation next to the mouse, driven with a real pointer (xdotool): the mouse rests on a word that the index declares and a
short toast shows its declaration and the first sentence of its comment, it stays and the whole toast shows the comment with the
words that lead on; clicking one of them shows what it names (and Back and Forward go through what was read), the buttons go to the
declaration, a toast goes when the mouse moves on, leaves the text or clicks, and it stays away when the user switched it off or a
dialog is open. The stripe of the toast is the colour of the language of the declaration, and its text is in the font of the desktop.

What a toast says is made by ``ogmkdev/frame/documentation.py`` (the tests of that need no window: test_frame_documentation.py), the
popover that shows it is ``ogmkdev/frame/toasts.py``, and the time the mouse has to rest is ``ogmkdev/frame/pointer.py``. These tests
prove that the mouse, the editor, the index, the popover and the style work together.

Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are skipped.
"""

import os
import shutil
import subprocess
import unittest
from unittest import mock

from ogmkdev import langcolors
from tests.frame_support import (GTK_AVAILABLE, SKIP_REASON, FrameTestCase, editor_point, move_mouse, pump_until, text_area_of, walk,
                                 window_pixels, write)

if GTK_AVAILABLE:
    import gi

    gi.require_version("GdkX11", "4.0")
    from gi.repository import GdkX11, Gtk, Pango  # noqa: E402

    from ogmkdev.frame import toasts as toast_module  # noqa: E402
    from ogmkdev.kit.interact import Field, Place, Toast  # noqa: E402

CART = """<?php

namespace Shop;

/**
 * A shopping cart that {@link Money} is put in.
 *
 * It holds the lines of an order and adds them up.
 *
 * @see Order
 * @see https://example.com/cart
 */
class Cart extends Basket
{
    /**
     * Adds up the lines.
     *
     * @param Line $line the line to add
     * @return Money the new total
     */
    public function total(Line $line): Money
    {
        return 0.0;
    }
}
"""


def declared(name, summary):
    return f"<?php\n\nnamespace Shop;\n\n/** {summary} */\nclass {name}\n{{\n}}\n"


USE = """<?php

use Shop\\Cart;

$cart = new Cart();
echo $cart->total(new Line());
echo $cart;
echo strlen("x");
"""
DUPLICATES = "<?php\n\n$one = new Dup();\n"
PYTHON_TOOL = '''def build_report(width):
    """Builds the report.

    Args:
        width: the line width.
    """
    return ""
'''
PYTHON_MAIN = "from tool import build_report\n\nprint(build_report(10))\n"
HOVER_OFF = "root = true\n\n[*]\nogmkdev_hover_docs = off\n"


def xdotool(*args):
    subprocess.run(["xdotool", *map(str, args)], check=False)


def mouse_location():
    shown = subprocess.run(["xdotool", "getmouselocation", "--shell"], capture_output=True, text=True).stdout
    values = dict(line.split("=") for line in shown.split() if "=" in line)
    return int(values["X"]), int(values["Y"])


def glide(target, steps=14, pause=0.02):
    """The mouse goes from where it is to a point of the screen in small steps, as a hand does: a jump into a popover is no way in."""
    x, y = mouse_location()
    for step in range(1, steps + 1):
        xdotool("mousemove", x + (target[0] - x) * step // steps, y + (target[1] - y) * step // steps)
        pump_until(lambda: False, timeout=pause)
    pump_until(lambda: False, timeout=0.15)


def screen_point(widget, dx=0.0, dy=0.0):
    """The point of the X screen at (``dx``, ``dy``) in a widget of a popover (the popover is a window of its own)."""
    native = widget.get_native()
    found, bounds = widget.compute_bounds(native)
    assert found, "the widget is not in its popover"
    xid = GdkX11.X11Surface.get_xid(native.get_surface())
    shown = subprocess.run(["xdotool", "getwindowgeometry", "--shell", str(xid)], capture_output=True, text=True).stdout
    values = dict(line.split("=") for line in shown.split() if "=" in line)
    shift_x, shift_y = native.get_surface_transform()
    return int(int(values["X"]) + shift_x + bounds.get_x() + dx), int(int(values["Y"]) + shift_y + bounds.get_y() + dy)


def word_offset(label, word):
    """Where a word of a label is in it: (x, y) of the middle of its first letter."""
    text = label.get_text()
    at = text.index(word)
    rectangle = label.get_layout().index_to_pos(len(text[:at].encode()))
    origin_x, origin_y = label.get_layout_offsets()
    return origin_x + rectangle.x / Pango.SCALE + 3, origin_y + (rectangle.y + rectangle.height / 2) / Pango.SCALE


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def close(first, second, tolerance=4):
    return all(abs(a - b) <= tolerance for a, b in zip(first, second, strict=True))


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class ToastTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.cart = write(self.folder, "src/Cart.php", CART)
        for name, summary in (("Money", "An amount of money."), ("Line", "One line of an order."),
                              ("Basket", "Something that holds things."), ("Order", "An order of a customer.")):
            write(self.folder, f"src/{name}.php", declared(name, summary))
        write(self.folder, "src/a/Dup.php", "<?php\n\nnamespace A;\n\n/** The first one. */\nclass Dup\n{\n}\n")
        write(self.folder, "src/b/Dup.php", "<?php\n\nnamespace B;\n\n/** The second one. */\nclass Dup\n{\n}\n")
        write(self.folder, "composer.json", "{}\n")
        self.use = write(self.folder, "use.php", USE)
        self.dup = write(self.folder, "dup.php", DUPLICATES)
        self.tool = write(self.folder, "tool.py", PYTHON_TOOL)
        self.main = write(self.folder, "main.py", PYTHON_MAIN)

    # ------------------------------------------------------------------------------------------------------------ helpers

    def open(self, mode="light", focus=None):
        """A frame with the project's files and the index built, and ``focus`` (the file with the uses) the editor that has it."""
        frame = self.frame([self.use, self.cart, self.dup, self.main, self.tool], mode=mode)
        self.wait_for_index(frame, "Shop\\Cart", "Shop\\Money", "Shop\\Order", "Shop\\Basket", "A\\Dup", "B\\Dup", "build_report")
        self.focus(frame, focus or self.use)
        pump_until(lambda: False, timeout=0.6)
        return frame

    def point(self, frame, path, line, marker, offset=1):
        with open(path, encoding="utf-8") as handle:
            text = handle.read().split("\n")[line - 1]
        point = editor_point(frame, path, line, text.index(marker) + offset)
        self.assertIsNotNone(point, f"no character of {marker!r} on line {line} of {os.path.basename(path)}")
        return point

    def rest_on(self, frame, path, line, marker, offset=1, whole=False):
        """The mouse goes to a word and rests until the toast is up: the short one, or with ``whole`` the whole one."""
        self.assertTrue(move_mouse(frame, self.point(frame, path, line, marker, offset), settle=0.05))
        wanted = 2 if whole else 1
        self.assertTrue(pump_until(lambda: frame.pointers._shown == wanted and frame.toasts.visible, timeout=8),
                        f"no toast of level {wanted}: shown {frame.pointers._shown}, up {frame.toasts.visible}")
        if whole:
            pump_until(lambda: False, timeout=0.5)  # it is placed and drawn
        return frame.toasts

    def card(self, frame):
        return next(widget for widget in walk(frame.toasts.popover) if widget.has_css_class("ogmkdev-toast"))

    def labels(self, frame, css_class):
        return [widget for widget in walk(frame.toasts.popover) if isinstance(widget, Gtk.Label) and widget.has_css_class(css_class)]

    def body(self, frame):
        return self.labels(frame, "ogmkdev-toast-body")[0]

    def title(self, frame):
        return self.labels(frame, "ogmkdev-toast-title")[0]

    def buttons(self, frame):
        return [widget for widget in walk(frame.toasts.popover) if isinstance(widget, Gtk.Button)]

    def button(self, frame, label=None, tip=None):
        for button in self.buttons(frame):
            if (label is not None and button.get_label() == label) or (tip is not None and button.get_tooltip_text() == tip):
                return button
        self.fail(f"no button {label or tip!r} in the toast: {[b.get_label() or b.get_tooltip_text() for b in self.buttons(frame)]}")

    def into_the_toast(self, frame):
        """The mouse goes straight down from the word into the toast, the way a hand takes."""
        x, _ = mouse_location()
        _, top = screen_point(self.card(frame), 0, 0)
        glide((x + 6, top + 6))
        self.assertTrue(pump_until(lambda: frame.toasts._inside, timeout=3), "the toast does not know that the mouse is in it")

    def click_on(self, frame, widget, dx=None, dy=None):
        """A real click on a widget of the toast (its middle, or at ``dx``, ``dy``): the mouse goes into the toast first."""
        if not frame.toasts._inside:
            self.into_the_toast(frame)
        width, height = widget.get_width(), widget.get_height()
        glide(screen_point(widget, width / 2 if dx is None else dx, height / 2 if dy is None else dy), steps=8)
        xdotool("click", 1)
        pump_until(lambda: False, timeout=0.7)

    def click_word(self, frame, word):
        """A real click on a word of the text of the toast that leads on."""
        label = self.body(frame)
        dx, dy = word_offset(label, word)
        self.click_on(frame, label, dx, dy)

    def refs_of(self, frame):
        toast = frame.toasts.trail.current
        return [toast.body[ref.start:ref.stop] for ref in toast.refs]

    # ------------------------------------------------------------------------------------- what the mouse resting shows

    def test_the_mouse_resting_on_a_word_shows_its_declaration_and_the_first_sentence_of_its_comment(self):
        frame = self.open()
        toasts = self.rest_on(frame, self.use, 5, "Cart", 2)
        toast = toasts.trail.current
        self.assertEqual("class Cart extends Basket", toast.title)
        self.assertEqual("A shopping cart that Money is put in.", toast.body)
        self.assertEqual("doc", toast.kind)
        self.assertEqual("class Cart extends Basket", self.title(frame).get_text())
        self.assertEqual(toast.body, self.body(frame).get_text())
        self.assertEqual(0, len(self.labels(frame, "ogmkdev-toast-links")) + len(self.buttons(frame)), "the short one has no buttons")

    def test_a_word_that_leads_nowhere_has_no_toast(self):
        frame = self.open()
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 8, "strlen", 2)))
        self.assertFalse(pump_until(lambda: frame.toasts.visible, timeout=2.2), "a function of the language is no declaration")
        self.assertFalse(frame.toasts.visible)

    def test_the_mouse_staying_shows_the_whole_comment_with_the_tags_and_where_the_word_is_declared(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        text = self.body(frame).get_text()
        for line in ("A shopping cart that Money is put in.", "It holds the lines of an order and adds them up.",
                     "@see Order", "@see https://example.com/cart", "class · Cart.php:13"):
            self.assertIn(line, text)
        self.assertEqual(["Basket"], [button.get_label() for button in self.buttons(frame)
                                      if button.has_css_class("ogmkdev-toast-link")], "the supertype leads on")
        self.assertEqual(["Go to Declaration", "Open Beside", "Find Usages"],
                         [button.get_label() for button in self.buttons(frame) if not button.has_css_class("ogmkdev-toast-link")])

    def test_the_tags_of_a_method_name_their_types(self):
        frame = self.open()
        self.rest_on(frame, self.use, 6, "total", 2, whole=True)
        text = self.body(frame).get_text()
        self.assertIn("@param Line $line the line to add", text)
        self.assertIn("@return Money the new total", text)
        self.assertEqual(["Line", "Money"], self.refs_of(frame), "a type that the index declares leads on, a variable does not")

    def test_the_words_that_lead_on_are_links_of_the_text_and_nothing_else_is(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.assertEqual(["Money", "Order", "https://example.com/cart"], self.refs_of(frame))
        markup = self.body(frame).get_label()
        self.assertEqual(3, markup.count("<a href="), markup)
        self.assertNotIn("Basket</a>", markup, "the supertype is a button, it is not in the text")

    # ---------------------------------------------------------------------------------------- what a click on it leads to

    def test_a_click_on_a_word_of_the_text_shows_what_it_names_and_back_and_forward_go_through_what_was_read(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.click_word(frame, "Order")
        self.assertTrue(frame.toasts.visible, "the toast stays and shows what the word names")
        self.assertEqual("class Order", frame.toasts.trail.current.title)
        self.assertEqual("class Order", self.title(frame).get_text())
        self.assertTrue(frame.toasts.trail.can_back)
        self.assertFalse(frame.toasts.trail.can_forward)
        self.click_on(frame, self.button(frame, tip="Back"))
        self.assertEqual("class Cart extends Basket", self.title(frame).get_text(), "back is the toast that it came from")
        self.assertTrue(frame.toasts.trail.can_forward)
        self.click_on(frame, self.button(frame, tip="Forward"))
        self.assertEqual("class Order", self.title(frame).get_text())

    def test_the_types_of_the_tags_lead_on_to_their_documentation(self):
        frame = self.open()
        self.rest_on(frame, self.use, 6, "total", 2, whole=True)
        self.click_word(frame, "Money")
        self.assertEqual("class Money", self.title(frame).get_text())
        self.assertEqual("An amount of money.", self.body(frame).get_text().split("\n")[0])

    def test_a_supertype_is_a_button_that_leads_on_and_the_way_goes_on_from_there(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.click_on(frame, self.button(frame, label="Basket"))
        self.assertEqual("class Basket", self.title(frame).get_text())
        self.assertIn("Something that holds things.", self.body(frame).get_text())
        self.assertTrue(frame.toasts.trail.can_back)

    def test_an_address_leads_to_the_browser_and_the_toast_stays(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        with mock.patch.object(toast_module, "open_address") as opened:
            self.click_word(frame, "https://example.com/cart")
        opened.assert_called_once_with("https://example.com/cart")
        self.assertEqual("class Cart extends Basket", self.title(frame).get_text(), "an address has no toast to show")

    def test_a_word_with_several_declarations_lists_them_and_each_leads_to_its_own(self):
        frame = self.open(focus=self.dup)
        self.rest_on(frame, self.dup, 3, "Dup", 1)
        self.assertEqual("2 definitions of Dup", self.title(frame).get_text())
        self.assertIn("Dup.php:6", self.body(frame).get_text())
        pump_until(lambda: frame.pointers._shown == 2, timeout=6)
        pump_until(lambda: False, timeout=0.5)
        links = [button for button in self.buttons(frame) if button.has_css_class("ogmkdev-toast-link")]
        self.assertEqual(2, len(links), [button.get_label() for button in links])
        self.click_on(frame, links[1])
        self.assertEqual("class Dup", self.title(frame).get_text())
        self.assertIn("The second one." if "b/Dup" in links[1].get_tooltip_text() else "The first one.", self.body(frame).get_text())

    # ---------------------------------------------------------------------------------------------- what the buttons do

    def test_go_to_declaration_opens_the_file_of_the_declaration_and_takes_the_toast_away(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.click_on(frame, self.button(frame, label="Go to Declaration"))
        self.assertTrue(pump_until(lambda: frame.area.current_path() == self.cart, timeout=8), frame.area.current_path())
        self.assertFalse(frame.toasts.visible)

    def test_open_beside_opens_it_in_the_pane_next_to_this_one(self):
        """Cart.php is open in a tab of the pane the mouse rests in: the declaration is shown in the new pane all the same, and that pane
        is not left empty (more of it in test_ui_frame_beside.py)."""
        frame = self.open()
        self.assertEqual(1, len(frame.area.panes))
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.click_on(frame, self.button(frame, label="Open Beside"))
        self.assertTrue(pump_until(lambda: len(frame.area.panes) == 2, timeout=8), "the editor area is split")
        self.assertFalse(frame.toasts.visible)

        def shown(index):
            pane = frame.area.panes[index]
            return frame.area.pages.get(pane.get_nth_page(pane.get_current_page())) if pane.get_n_pages() else None

        self.assertTrue(pump_until(lambda: shown(1) == self.cart, timeout=8), f"the new pane shows {shown(1)}, not the declaration")
        self.assertEqual(self.use, shown(0), "and the pane the toast was in shows what it showed")
        self.assertEqual(1, frame.area.panes[1].get_n_pages())

    def test_find_usages_asks_for_the_usages_of_the_word(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        with mock.patch.object(frame, "find_usages_of") as found:
            self.click_on(frame, self.button(frame, label="Find Usages"))
        found.assert_called_once_with("Cart")
        self.assertFalse(frame.toasts.visible)

    # ------------------------------------------------------------------------------------------- when the toast goes

    def test_the_toast_stays_while_the_mouse_is_in_it_and_goes_a_moment_after_the_mouse_has_left_it_and_the_text(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        self.into_the_toast(frame)
        pump_until(lambda: False, timeout=toast_module.GRACE_MS / 1000 * 3)
        self.assertTrue(frame.toasts.visible, "it stays while the mouse is in it, longer than the moment of grace")
        glide((mouse_location()[0], mouse_location()[1] + 400), steps=10)  # out through the bottom of the toast, off the text
        self.assertTrue(pump_until(lambda: not frame.toasts.visible, timeout=4), "it went after the mouse left it")

    def test_the_toast_goes_when_the_mouse_leaves_the_text(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2)
        self.assertTrue(move_mouse(frame, (400, 6), settle=0.1))  # the menu bar
        self.assertTrue(pump_until(lambda: not frame.toasts.visible, timeout=4), "it is gone a moment after the mouse left the text")

    def test_the_toast_goes_a_moment_after_the_mouse_has_moved_to_a_word_that_has_none(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2)
        self.assertEqual("class Cart extends Basket", self.title(frame).get_text())
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 5, "$cart", 2), settle=0.05))  # left of it, off the toast
        self.assertTrue(pump_until(lambda: not frame.toasts.visible, timeout=3), "it goes, after the moment of grace")

    def test_the_toast_of_another_word_takes_the_place_of_the_one_of_the_word_before(self):
        frame = self.open()
        self.rest_on(frame, self.use, 6, "total", 2)
        self.assertEqual(6, frame.toasts.place.line)
        self.assertIn("total", self.title(frame).get_text())
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 3, "Cart", 1), settle=0.05))  # above it: the toast covers below
        self.assertTrue(pump_until(lambda: frame.toasts.visible and frame.toasts.place.line == 3 and frame.pointers._shown == 1,
                                   timeout=6), "the toast of the new word comes")
        self.assertEqual("class Cart extends Basket", self.title(frame).get_text())

    def test_a_click_in_the_text_takes_the_toast_away_and_it_does_not_come_back_while_the_mouse_stays_on_the_word(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2)
        xdotool("click", 1)
        self.assertTrue(pump_until(lambda: not frame.toasts.visible, timeout=3), "a click takes it away")
        self.assertFalse(pump_until(lambda: frame.toasts.visible, timeout=2.2), "it does not come back on the same word")

    # ------------------------------------------------------------------------------------------ when it is not wanted

    def test_the_toast_stays_away_when_the_user_switched_it_off_in_editorconfig(self):
        write(self.folder, ".editorconfig", HOVER_OFF)
        frame = self.open()
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), settle=0.05))
        self.assertFalse(pump_until(lambda: frame.toasts.visible, timeout=2.4), "neither the short nor the whole one")
        self.assertEqual(0, frame.pointers._shown)

    def test_the_toast_stays_away_while_a_dialog_is_open_and_comes_when_it_is_closed(self):
        frame = self.open()
        question = Gtk.Window(title="A question")  # a window that is not shown holds no input of GTK: the gate of the application is tested
        self.addCleanup(question.destroy)
        name = frame.manage.dialogs.custom("A question", lambda closed: question, modal=True)
        self.assertIsNotNone(frame.manage.windows.modal(), "the dialog is a modal window of the application")
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 5, "Cart", 2), settle=0.05))
        self.assertFalse(pump_until(lambda: frame.toasts.visible, timeout=2.2), "no toast over a question")
        frame.manage.windows.closed(name)
        self.assertIsNone(frame.manage.windows.modal())
        self.assertTrue(move_mouse(frame, self.point(frame, self.use, 6, "total", 2), settle=0.05))
        self.assertTrue(pump_until(lambda: frame.toasts.visible, timeout=6), "with the dialog closed the toast comes again")

    # ----------------------------------------------------------------------------------------------- how it looks

    def check_stripe(self, mode, path, line, marker, key):
        frame = self.open(mode=mode, focus=path)
        toasts = self.rest_on(frame, path, line, marker, 2)
        card = self.card(frame)
        self.assertEqual(key, toasts.trail.current.language)
        self.assertEqual([langcolors.css_class(key)], [name for name in card.get_css_classes() if name.startswith("ogmkdev-lang-")])
        pump_until(lambda: False, timeout=0.4)
        drawn = None
        for _ in range(6):
            try:
                drawn = window_pixels(card)
                break
            except TypeError:
                pump_until(lambda: False, timeout=0.3)
        self.assertIsNotNone(drawn, "the toast could not be drawn")
        row = drawn.height // 2
        stripe = [drawn[x, row] for x in range(card.get_margin_start(), card.get_margin_start() + 4)]
        self.assertTrue(any(close(pixel, rgb(langcolors.COLORS[key])) for pixel in stripe),
                        f"{mode}: the stripe of the toast of a {key} declaration is {langcolors.COLORS[key]}: {stripe}")

    def test_the_stripe_of_a_toast_is_the_colour_of_the_language_of_the_declaration_in_the_light_mode(self):
        self.check_stripe("light", self.use, 5, "Cart", "php")

    def test_the_stripe_of_a_toast_is_the_colour_of_the_language_of_the_declaration_in_the_dark_mode(self):
        self.check_stripe("dark", self.use, 5, "Cart", "php")

    def test_a_declaration_in_python_has_the_stripe_of_python(self):
        self.check_stripe("light", self.main, 3, "build_report", "python")

    def test_the_text_of_a_toast_is_in_the_font_of_the_desktop_and_the_code_in_monospace(self):
        frame = self.open()
        self.rest_on(frame, self.use, 5, "Cart", 2, whole=True)
        desktop = Pango.FontDescription.from_string(Gtk.Settings.get_default().get_property("gtk-font-name")).get_family()
        editor = text_area_of(frame, self.use).get_pango_context().get_font_description().get_family()
        text = self.body(frame).get_pango_context().get_font_description().get_family()
        self.assertEqual(desktop, text, "the text of the toast is the font of the desktop")
        self.assertNotEqual(editor, text, "not the font of the editor that the toast hangs on")
        self.assertIn("mono", self.title(frame).get_pango_context().get_font_description().get_family().lower(),
                      "the declaration is code")

    def test_a_toast_of_a_template_is_a_box_of_its_own_with_the_places_that_are_filled_in_marked(self):
        frame = self.open()
        spot = frame.editors.char_xy(self.use, 5, 13)
        place = Place(path=self.use, line=5, column=13, x=spot[0], y=spot[1], word="Cart", word_start=13, word_end=17)
        body = "class Name\n{\n    public function run()\n    {\n    }\n}"
        toast = Toast("template", "class", body, fields=(Field("name", "Name", 6, 10), Field("run", "run", 28, 31)), big=True)
        with mock.patch.object(frame.pointers, "poll", return_value=0):  # the mouse is nowhere near: it would say it left the text
            self.assertTrue(frame.toasts.show(place, [toast]))
            pump_until(lambda: False, timeout=0.6)
            self.assert_template_box(frame, toast)
        frame.toasts.hide()
        self.assertFalse(frame.toasts.visible)

    def assert_template_box(self, frame, toast):
        card = self.card(frame)
        self.assertTrue(card.has_css_class("ogmkdev-toast-template") and card.has_css_class("ogmkdev-toast-big"))
        self.assertGreaterEqual(frame.toasts.popover.get_width(), toast_module.WIDE, "a box of its own size")
        label = self.body(frame)
        self.assertTrue(label.has_css_class("ogmkdev-toast-code"), "the code of a template is monospace")
        self.assertEqual(2, label.get_label().count('underline="single"'), "the two places are marked")
        self.assertNotIn("<a href=", label.get_label())
        self.assertTrue(any(isinstance(widget, Gtk.ScrolledWindow) for widget in walk(card)), "it scrolls when it is long")


if __name__ == "__main__":
    unittest.main()
