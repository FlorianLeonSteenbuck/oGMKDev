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


if __name__ == "__main__":
    unittest.main()
