"""The tabs of the editor area are striped in the colour of the language of their file (``ogmkdev/langcolors.py``), and the stripe is
what GTK draws, in the light and in the dark mode."""

import os
import unittest

from ogmkdev import langcolors
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, window_pixels, write

if GTK_AVAILABLE:
    from gi.repository import Gtk  # noqa: F401


def language_classes(widget):
    return sorted(name for name in widget.get_css_classes() if name.startswith("ogmkdev-lang-"))


def close(first, second, tolerance=3):
    return all(abs(a - b) <= tolerance for a, b in zip(first, second, strict=True))


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class LanguageTabTests(FrameTestCase):
    NAMES = ("app.php", "tool.py", "schema.mysql.sql", "main.go", "notes.txt")

    def opened(self, mode="light"):
        paths = [write(self.folder, name, "x\n") for name in self.NAMES]
        frame = self.frame(paths[:1], mode=mode)
        for path in paths[1:]:
            frame.open_file(path)
        pump_until(lambda: len(frame.area.pages) == len(paths), timeout=10)
        pump_until(lambda: False, timeout=0.5)
        return frame, {os.path.basename(path): page for page, path in frame.area.pages.items()}

    def test_a_tab_has_the_class_of_the_language_of_its_file(self):
        frame, pages = self.opened()
        expected = {"app.php": "php", "tool.py": "python", "schema.mysql.sql": "sql_mysql", "main.go": "go"}
        for name, key in expected.items():
            tab = frame.area.tabs[pages[name]]
            self.assertEqual(key, frame.area.languages[pages[name]], name)
            self.assertEqual([langcolors.css_class(key)], language_classes(tab), name)
            self.assertTrue(tab.has_css_class("ogmkdev-tab"), name)

    def test_the_tab_of_plain_text_has_no_stripe(self):
        frame, pages = self.opened()
        tab = frame.area.tabs[pages["notes.txt"]]
        self.assertEqual("text", frame.area.languages[pages["notes.txt"]])
        self.assertEqual([], language_classes(tab))

    def test_a_buffer_without_a_file_has_no_stripe(self):
        frame, _ = self.opened()
        page = frame.area.open(None)
        self.assertIsNotNone(page)
        self.assertEqual([], language_classes(frame.area.tabs[page]))

    def test_a_file_saved_under_another_name_is_striped_as_the_language_of_the_new_name(self):
        frame, pages = self.opened()
        page = pages["notes.txt"]
        frame.area.rename(page, os.path.join(self.folder, "notes.py"))
        self.assertEqual(["ogmkdev-lang-python"], language_classes(frame.area.tabs[page]))
        frame.area.rename(page, os.path.join(self.folder, "notes.rs"))
        self.assertEqual(["ogmkdev-lang-rust"], language_classes(frame.area.tabs[page]), "the old one is gone")
        frame.area.rename(page, os.path.join(self.folder, "notes.txt"))
        self.assertEqual([], language_classes(frame.area.tabs[page]))

    def test_the_language_of_editorconfig_decides(self):
        write(self.folder, ".editorconfig", "root = true\n\n[query.sql]\nogmkdev_language = mssql\n")
        path = write(self.folder, "query.sql", "select 1\n")
        frame = self.frame([path])
        page = next(iter(frame.area.pages))
        self.assertEqual(["ogmkdev-lang-sql_mssql"], language_classes(frame.area.tabs[page]))

    def test_a_closed_tab_is_forgotten(self):
        frame, pages = self.opened()
        page = pages["tool.py"]
        frame.area._close_page(page)
        pump_until(lambda: page not in frame.area.tabs, timeout=5)
        self.assertNotIn(page, frame.area.tabs)
        self.assertNotIn(page, frame.area.languages)

    def test_the_panes_of_the_editors_are_marked_and_the_tool_tabs_are_not(self):
        frame, _ = self.opened()
        self.assertTrue(all(pane.has_css_class("ogmkdev-editor-pane") for pane in frame.area.panes))
        frame.area.split_right()
        self.assertEqual(2, len(frame.area.panes))
        self.assertTrue(all(pane.has_css_class("ogmkdev-editor-pane") for pane in frame.area.panes))
        for notebook in frame.shell.notebooks.values():
            self.assertFalse(notebook.has_css_class("ogmkdev-editor-pane"))

    def drawn(self, frame):
        """The frame as GTK draws it; a frame that has not been laid out yet draws nothing, so it is asked again a moment later."""
        for _ in range(8):
            if frame.get_width() > 0 and frame.get_height() > 0:
                try:
                    return window_pixels(frame)
                except TypeError:
                    pass
            pump_until(lambda: False, timeout=0.4)
        return window_pixels(frame)

    def stripe_of(self, frame, page, pixels):
        """The colour of the stripe on the top edge of the tab of a page, as it is drawn."""
        found, bounds = frame.area.tabs[page].compute_bounds(frame)
        self.assertTrue(found)
        x, y = int(bounds.get_x() + bounds.get_width() / 2), int(bounds.get_y())
        return [pixels[x, y + offset] for offset in (0, 1, 2)]

    def check_drawn(self, mode):
        frame, pages = self.opened(mode)
        notebook = frame.area.active
        for name, key in (("tool.py", "python"), ("schema.mysql.sql", "sql_mysql"), ("main.go", "go")):
            notebook.set_current_page(notebook.page_num(pages[name]))
            pump_until(lambda: False, timeout=0.5)
            stripe = self.stripe_of(frame, pages[name], self.drawn(frame))
            self.assertTrue(any(close(pixel, rgb(langcolors.COLORS[key])) for pixel in stripe),
                            f"{mode} {name}: the stripe of the tab that is shown is the colour of {key}: {stripe}")

    def test_the_stripe_of_the_tab_that_is_shown_is_drawn_in_the_colour_of_its_language_in_the_light_mode(self):
        self.check_drawn("light")

    def test_the_stripe_of_the_tab_that_is_shown_is_drawn_in_the_colour_of_its_language_in_the_dark_mode(self):
        self.check_drawn("dark")

    def test_a_tab_that_is_behind_has_a_dimmer_stripe_than_the_one_that_is_shown(self):
        frame, pages = self.opened()
        notebook = frame.area.active
        notebook.set_current_page(notebook.page_num(pages["tool.py"]))
        pump_until(lambda: False, timeout=0.5)
        pixels = self.drawn(frame)
        shown = self.stripe_of(frame, pages["tool.py"], pixels)
        behind = self.stripe_of(frame, pages["main.go"], pixels)
        self.assertTrue(any(close(pixel, rgb(langcolors.COLORS["python"])) for pixel in shown))
        go, chrome = rgb(langcolors.COLORS["go"]), rgb(frame_chrome(frame))
        blended = tuple(round(0.55 * colour + 0.45 * base) for colour, base in zip(go, chrome, strict=True))
        self.assertTrue(any(close(pixel, blended, 4) for pixel in behind), f"55% of its colour over the chrome ({blended}): {behind}")
        self.assertFalse(any(close(pixel, go, 4) for pixel in behind), f"not in its full colour: {behind}")

    def test_two_tabs_of_different_languages_are_striped_differently(self):
        frame, pages = self.opened()
        pixels = self.drawn(frame)
        stripes = {name: self.stripe_of(frame, pages[name], pixels)[1] for name in ("app.php", "tool.py", "schema.mysql.sql", "main.go")}
        self.assertEqual(4, len({tuple(pixel) for pixel in stripes.values()}), stripes)


def frame_chrome(frame):
    from ogmkdev import theme

    return theme.palette(frame.mode, frame.scheme)["chrome"]


if __name__ == "__main__":
    unittest.main()
