"""The shape of the cursor of the Howl editors: a line, a block or an underline (the settings ogmkdev_cursor_style and
ogmkdev_cursor_blink), the same shape for the extra carets of a multiple selection, and the same shape, dimmed, in an editor
that has no focus.

The tests look at the pixels GTK draws (``window_pixels``): the file starts with empty lines, so the cursor of such a line is
the only ink on it.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, window_pixels, write

if GTK_AVAILABLE:
    from ogmkdev import theme
    from ogmkdev.frame import theme as frame_theme
    from ogmkdev.settings import SettingsStore


def distance(first, second) -> int:
    return max(abs(a - b) for a, b in zip(first, second))


class Box:
    """The bounding box (x0, y0, x1, y1, both ends included) of the ink in a rectangle of pixels, None when there is none."""

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    @property
    def width(self):
        return self.x1 - self.x0 + 1

    @property
    def height(self):
        return self.y1 - self.y0 + 1

    def __repr__(self):
        return f"Box({self.x0},{self.y0}..{self.x1},{self.y1}: {self.width}x{self.height})"


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class CursorShapeTests(FrameTestCase):
    def tearDown(self):
        for frame in self._frames[:1]:
            frame.editors.cursor_style("line", 500)  # the shape is Howl's, one for the process: the next test starts as usual
        super().tearDown()

    def open_editor(self, mode="light"):
        """A frame whose editor shows three empty lines and a word, the cursor on the first line, steady (no blinking)."""
        self.mode = mode
        self.path = write(self.folder, "empty-lines.txt", "\n\n\nalpha\n")
        frame = self.frame([self.path], mode=mode)
        self.focus(frame, self.path)
        frame.editors.command("cursor-goto-line 1:1")
        self.shape(frame, "line")
        return frame

    def shape(self, frame, style, blink="off"):
        """The shape (and steady or blinking cursor) the way a user sets it: in the settings, which the frame applies."""
        SettingsStore(self.folder).apply("project", {"ogmkdev_cursor_style": style, "ogmkdev_cursor_blink": blink})
        frame._settings_changed()  # the settings window does this when it saves
        wanted = (style, 0 if blink == "off" else 500)
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == wanted),
                        f"{frame.editors.cursor_style()} is not {wanted}")
        self.settle(frame)

    def settle(self, frame, seconds=0.4):
        pump_until(lambda: False, timeout=seconds)

    def focus_editor(self, frame):
        frame.open_file(self.path)
        self.settle(frame)

    def lines(self, frame):
        """(first x of the text, top y of line 1, height of a line) found from the highlight of the current line."""
        pixels = window_pixels(frame)
        colours = theme.palette(self.mode)
        probe_x = int(pixels.width * 0.8)
        rows = [y for y in range(pixels.height) if pixels[probe_x, y] == self._rgb(colours["current_line"])]
        self.assertTrue(rows, "the current line is not highlighted")
        top, bottom = rows[0], rows[0]
        for y in rows[1:]:
            if y != bottom + 1:
                break
            bottom = y
        middle = (top + bottom) // 2
        x = probe_x
        while x > 0 and pixels[x - 1, middle] != self._rgb(colours["gutter_background"]):
            x -= 1
        return pixels, x, top, bottom - top + 1

    @staticmethod
    def _rgb(colour):
        return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))

    def ink(self, frame, line=1, colour="active"):
        """The box of the ink of the cursor on a line (1 to 3, empty lines), with the pixels that make it and the colour of
        the line's background; the box is None when the line has no ink. ``colour`` is the cursor colour it should have."""
        pixels, left, top, height = self.lines(frame)
        colours = theme.palette(self.mode)
        y0 = top + (line - 1) * height
        background = pixels[left + 200, y0 + height // 2]
        wanted = self._rgb(frame_theme.caret_colours(colours)[colour])
        threshold = max(distance(wanted, background) // 4, 8)
        found = [(x, y) for y in range(y0, y0 + height) for x in range(left, left + 60)
                 if distance(pixels[x, y], background) >= threshold]
        if not found:
            return None, pixels, background, y0, height
        xs, ys = [x for x, _ in found], [y for _, y in found]
        return Box(min(xs), min(ys), max(xs), max(ys)), pixels, background, y0, height

    # ------------------------------------------------------------------- the three shapes, with the focus

    def test_the_default_is_a_line_that_blinks(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path])
        self.focus(frame, path)
        frame.editors.cursor_style("block", 0)  # what an earlier test may have left: Howl is one process
        frame._settings_changed()  # no setting names a shape, so the defaults apply
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == ("line", 500)),
                        f"{frame.editors.cursor_style()}")

    def test_a_line_is_thin_and_as_tall_as_the_text(self):
        for mode in ("light", "dark"):
            frame = self.open_editor(mode)
            self.shape(frame, "line")
            box, _pixels, _background, _y0, height = self.ink(frame)
            self.assertIsNotNone(box, mode)
            self.assertLessEqual(box.width, 4, f"{mode}: {box}")
            self.assertGreaterEqual(box.height, height * 0.8, f"{mode}: {box}")

    def test_a_block_is_as_wide_as_a_character_and_as_tall_as_the_text(self):
        for mode in ("light", "dark"):
            frame = self.open_editor(mode)
            self.shape(frame, "block")
            box, pixels, _background, _y0, height = self.ink(frame)
            self.assertIsNotNone(box, mode)
            self.assertGreaterEqual(box.width, 6, f"{mode}: {box}")
            self.assertGreaterEqual(box.height, height * 0.8, f"{mode}: {box}")
            middle = pixels[(box.x0 + box.x1) // 2, (box.y0 + box.y1) // 2]
            self.assertLessEqual(distance(middle, self._rgb(frame_theme.caret_colours(theme.palette(mode))["active"])), 8,
                                 f"{mode}: the block is filled")

    def test_an_underline_is_as_wide_as_a_character_and_lies_at_the_bottom_of_the_line(self):
        for mode in ("light", "dark"):
            frame = self.open_editor(mode)
            self.shape(frame, "underline")
            box, _pixels, _background, y0, height = self.ink(frame)
            self.assertIsNotNone(box, mode)
            self.assertGreaterEqual(box.width, 6, f"{mode}: {box}")
            self.assertLessEqual(box.height, 4, f"{mode}: {box}")
            self.assertGreaterEqual(box.y0, y0 + height * 0.5, f"{mode}: {box} lies in the lower half of the line")

    # --------------------------------------------------------------------- without the focus: the shape stays

    @staticmethod
    def strongest(pixels, box, background):
        """How far the strongest pixel of the box is from the background of the line."""
        return max(distance(pixels[x, y], background) for x in range(box.x0, box.x1 + 1) for y in range(box.y0, box.y1 + 1))

    def test_an_editor_without_focus_keeps_the_shape_and_dims_it(self):
        frame = self.open_editor()
        for style in ("line", "block", "underline"):
            self.shape(frame, style)
            self.focus_editor(frame)
            active, active_pixels, active_background, _y0, height = self.ink(frame, colour="active")
            frame.find_entry.grab_focus()  # the focus leaves the editor
            self.settle(frame)
            inactive, pixels, background, _y0, height = self.ink(frame, colour="inactive")
            self.assertIsNotNone(active, style)
            self.assertIsNotNone(inactive, f"{style}: the cursor of an editor without focus is seen")
            if style == "line":
                self.assertLessEqual(inactive.width, 4, f"{style}: {inactive}")
                self.assertGreaterEqual(inactive.height, height * 0.8, f"{style}: {inactive}")
            elif style == "block":
                self.assertGreaterEqual(inactive.width, 6, f"{style}: {inactive}")
                self.assertGreaterEqual(inactive.height, height * 0.8, f"{style}: {inactive}")
                middle = pixels[(inactive.x0 + inactive.x1) // 2, (inactive.y0 + inactive.y1) // 2]
                self.assertLessEqual(distance(middle, background), 8, f"{style}: the inactive block is its outline")
            else:
                self.assertGreaterEqual(inactive.width, 6, f"{style}: {inactive}")
                self.assertLessEqual(inactive.height, 3, f"{style}: {inactive}")
            self.assertLess(self.strongest(pixels, inactive, background) + 20,
                            self.strongest(active_pixels, active, active_background), f"{style}: the dimmed one is weaker")

    # ------------------------------------------------------------------------------------------ extra carets

    def test_the_extra_carets_have_the_shape_of_the_cursor(self):
        frame = self.open_editor()
        frame.editors.command("editor-add-caret-below")
        frame.editors.command("editor-add-caret-below")
        self.settle(frame)
        self.assertEqual(3, frame.editors.status()["carets"])
        for style in ("line", "block", "underline"):
            self.shape(frame, style)
            for line in (1, 2, 3):
                box, _pixels, _background, _y0, height = self.ink(frame, line=line)
                self.assertIsNotNone(box, f"{style}: the caret of line {line}")
                if style == "line":
                    self.assertLessEqual(box.width, 4, f"{style} line {line}: {box}")
                    self.assertGreaterEqual(box.height, height * 0.8, f"{style} line {line}: {box}")
                elif style == "block":
                    self.assertGreaterEqual(box.width, 6, f"{style} line {line}: {box}")
                    self.assertGreaterEqual(box.height, height * 0.8, f"{style} line {line}: {box}")
                else:
                    self.assertGreaterEqual(box.width, 6, f"{style} line {line}: {box}")
                    self.assertLessEqual(box.height, 4, f"{style} line {line}: {box}")

    # ---------------------------------------------------------------------------------------------- settings

    def test_the_settings_choose_the_shape_and_the_blinking(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == ("line", 500)))  # the defaults
        SettingsStore(self.folder).apply("project", {"ogmkdev_cursor_style": "block", "ogmkdev_cursor_blink": "off"})
        frame._settings_changed()  # the settings window does this when it saves
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == ("block", 0)),
                        f"{frame.editors.cursor_style()}")
        SettingsStore(self.folder).apply("project", {"ogmkdev_cursor_style": "underline", "ogmkdev_cursor_blink": "on"})
        frame._settings_changed()
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == ("underline", 500)),
                        f"{frame.editors.cursor_style()}")
        SettingsStore(self.folder).apply("project", {"ogmkdev_cursor_style": "line"})
        frame._settings_changed()
        self.assertTrue(pump_until(lambda: frame.editors.cursor_style() == ("line", 500)),
                        f"{frame.editors.cursor_style()}")

    def test_a_value_that_is_no_shape_changes_nothing(self):
        frame = self.frame()
        self.assertEqual(("block", 0), frame.editors.cursor_style("block", 0))
        self.assertEqual(("block", 0), frame.editors.cursor_style("triangle"))
        self.assertEqual(("block", 0), frame.editors.cursor_style())  # asking changes nothing
        self.assertEqual(("underline", 0), frame.editors.cursor_style("underline"))  # the interval stays

    def test_the_settings_dialog_offers_the_shapes(self):
        from ogmkdev.settings import SCHEMA

        shape = next(setting for setting in SCHEMA if setting.key == "ogmkdev_cursor_style")
        self.assertEqual(("line", "block", "underline"), shape.choices)
        self.assertEqual("line", shape.default)
        self.assertEqual(("Editor", "Cursor"), shape.category)
        blink = next(setting for setting in SCHEMA if setting.key == "ogmkdev_cursor_blink")
        self.assertEqual(("on", "off"), blink.choices)


if __name__ == "__main__":
    unittest.main()
