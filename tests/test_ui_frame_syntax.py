"""The Howl editors colour a focused file with the Python tokenizers: the frame sends the spans of the text (howl_syntax),
the editor draws them, and a changed text is coloured again. Needs PyGObject with GTK 4 and a display (run under
xvfb-run); otherwise it is skipped."""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, write

# "<?php\n$name = 'x';\n": "$name" starts at byte 7 and the string "'x'" at byte 15
SOURCE = "<?php\n$name = 'x';\n"


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SyntaxColourFrameTests(FrameTestCase):
    def test_the_focused_php_file_is_coloured_by_the_tokenizers(self):
        path = write(self.folder, "colours.php", SOURCE)
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        info = frame.editors.status()
        self.assertEqual("php", info["mode"])
        frame._follow_syntax(info, path)
        self.assertTrue(pump_until(lambda: frame.editors.style_at(path, 15) == "string", timeout=20))
        self.assertEqual("variable", frame.editors.style_at(path, 7))

    def test_a_typed_change_is_coloured_again(self):
        path = write(self.folder, "typed.php", SOURCE)
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        info = frame.editors.status()
        frame._follow_syntax(info, path)
        self.assertTrue(pump_until(lambda: frame.editors.style_at(path, 7) == "variable", timeout=20))
        # a comment line before the variable: "// note\n" is 8 bytes, so the variable moves from byte 7 to byte 15
        self.assertTrue(frame.editors.insert_before(path, 2, "// note\n"))
        self.assertTrue(pump_until(lambda: "note" in (frame.editors.text(path) or ""), timeout=10))
        frame._follow_syntax(frame.editors.status(), path)
        self.assertTrue(pump_until(lambda: frame.editors.style_at(path, 7) == "comment", timeout=20))
        self.assertEqual("variable", frame.editors.style_at(path, 15))

    def _long_php(self, name="long.php", functions=120):
        lines = ["<?php"]
        for number in range(functions):
            lines += [f"function item_{number}(int $a): int {{", f"    return $a + {number}; // note {number}", "}", ""]
        return write(self.folder, name, "\n".join(lines) + "\n")

    def _coloured_view(self, frame, path):
        """Whether the lines in view are styled as the editor has them now (the styling is not made first)."""
        state = frame.editors.view_state(path)
        return bool(state) and state["styled_to"] >= state["last_byte"] > 0

    def test_the_lines_in_view_are_coloured_without_a_scroll(self):
        # the colours arrive after the editor is shown: the lines in view are styled at once, not at the next scroll
        path = self._long_php()
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        self.assertTrue(pump_until(lambda: (frame.editors.view_state(path) or {}).get("spans", -1) > 0, timeout=20))
        self.assertTrue(self._coloured_view(frame, path), frame.editors.view_state(path))
        self.assertEqual("keyword", frame.editors.style_now(path, 7))  # "function" in the first function

    def test_the_view_stays_coloured_after_a_typed_change(self):
        path = self._long_php()
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        self.assertTrue(pump_until(lambda: (frame.editors.view_state(path) or {}).get("spans", -1) > 0, timeout=20))
        before = frame.editors.view_state(path)["spans"]
        self.assertTrue(frame.editors.insert_before(path, 2, "// a new first line\n"))
        # the colours move with the text at once ...
        text = frame.editors.text(path)
        offset = text.index("function") + 1
        self.assertEqual("keyword", frame.editors.style_now(path, offset))
        # ... and the frame's new colours come on top of them: the view is never without colours
        frame._follow_syntax(frame.editors.status(), path)
        self.assertTrue(pump_until(lambda: frame.editors.view_state(path)["spans"] != before, timeout=20))
        self.assertTrue(self._coloured_view(frame, path), frame.editors.view_state(path))
        self.assertEqual("keyword", frame.editors.style_now(path, offset))

    def test_a_scroll_and_a_jump_keep_the_colours(self):
        path = self._long_php(functions=400)
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        self.assertTrue(pump_until(lambda: (frame.editors.view_state(path) or {}).get("spans", -1) > 0, timeout=20))
        for line in (300, 900, 1500, 5):
            frame.open_file(path, line, 1)
            self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == line, timeout=10))
            self.assertTrue(pump_until(lambda: self._coloured_view(frame, path), timeout=10),
                            f"line {line}: {frame.editors.view_state(path)}")
        # a change at the top, then a jump to the end, then back: the new colours reach every place that is shown
        self.assertTrue(frame.editors.insert_before(path, 1, "// first\n"))
        frame._follow_syntax(frame.editors.status(), path)
        for line in (1500, 3):
            frame.open_file(path, line, 1)
            self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == line, timeout=10))
            self.assertTrue(pump_until(lambda: self._coloured_view(frame, path), timeout=20),
                            f"line {line}: {frame.editors.view_state(path)}")


if __name__ == "__main__":
    unittest.main()
