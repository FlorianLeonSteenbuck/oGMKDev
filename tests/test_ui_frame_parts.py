"""Languages inside languages, in a real frame: the text of a PHP heredoc named SQL or HTML is a text of that language, and the editor
keeps the languages apart. Each part has the mode of its language in Howl (so its colours, its completion and its code templates are
those of the language), the mouse and the keys ask the language at the pointer or at the cursor, and the checks of the frame find
what is wrong in a part at its line of the file.

The parts are found with the real heredoc scanner (``ogmkdev/injection.py``) and coloured by the real lexers of Howl's modes; the
unit tests are in test_injection.py, the Howl side in howl/spec/syntax_spans_spec.moon and howl/spec/editing/templates_spec.moon.

Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are skipped.
"""

import os
import shutil
import unittest

from tests.frame_support import (GTK_AVAILABLE, SKIP_REASON, FrameTestCase, click_mouse, editor_point, move_mouse, pump_until,
                                 send_keys, write)

SOURCE = (
    "<?php\n"                                                  # 1
    "$q = <<<SQL\n"                                            # 2
    "SELECT * FROM {$table} WHERE id = $id;\n"                 # 3
    "SQL;\n"                                                   # 4
    "$page = <<<HTML\n"                                        # 5
    "<link rel=\"stylesheet\" href=\"style.css\">\n"           # 6
    "<link rel=\"stylesheet\" href=\"gone.css\">\n"            # 7
    "HTML;\n"                                                  # 8
    "$x = 1;\n"                                                # 9
)

TRIGGERS = (
    "<?php\n"                                                  # 1
    "$q = <<<SQL\n"                                            # 2
    "sel\n"                                                    # 3
    "fo\n"                                                     # 4
    "SQL;\n"                                                   # 5
    "$h = <<<HTML\n"                                           # 6
    "di\n"                                                     # 7
    "sel\n"                                                    # 8
    "HTML;\n"                                                  # 9
    "fo\n"                                                     # 10
)

JSON_PART = (
    "<?php\n"                                                  # 1
    "$j = <<<JSON\n"                                           # 2
    "{\"a\": 1,\n"                                             # 3
    " \"b\": }\n"                                              # 4
    "JSON;\n"                                                  # 5
)


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class PartsTests(FrameTestCase):
    def open(self, name, text, *others):
        """A frame with the file ``name`` of ``text`` open and coloured: the colours are what tells Howl where the parts are."""
        write(self.folder, "style.css", "body { margin: 0; }\n")
        path = write(self.folder, name, text)
        frame = self.frame([path, *others])
        self.wait_for_file(frame, path)
        frame._follow_syntax(frame.editors.status(), path)
        self.assertTrue(pump_until(lambda: (frame.editors.view_state(path) or {}).get("spans", -1) > 0, timeout=20))
        pump_until(lambda: False, timeout=0.4)
        return frame, path

    def offset_of(self, text, marker, inside=0):
        """The byte offset (1-based) of the character ``inside`` characters into ``marker``."""
        return text.encode().index(marker.encode()) + 1 + inside

    # ------------------------------------------------------------------------------------------------- the modes

    def test_each_language_has_its_own_mode_in_the_editor(self):
        frame, path = self.open("page.php", SOURCE)
        mode = lambda marker, inside=0: frame.editors.mode_at(path, self.offset_of(SOURCE, marker, inside))  # noqa: E731
        self.assertEqual("php", mode("$q"))
        self.assertEqual("sql", mode("SELECT"))
        self.assertEqual("sql", mode("WHERE", 2))
        self.assertEqual("html", mode("<link", 3))
        self.assertEqual("php", mode("$x"))

    def test_the_php_of_an_interpolation_stays_php_inside_the_part(self):
        frame, path = self.open("page.php", SOURCE)
        self.assertEqual("php", frame.editors.mode_at(path, self.offset_of(SOURCE, "{$table}", 2)))
        self.assertEqual("php", frame.editors.mode_at(path, self.offset_of(SOURCE, "$id", 1)))
        self.assertEqual("sql", frame.editors.mode_at(path, self.offset_of(SOURCE, "{$table}", 8)), "the text after it is SQL again")

    def test_the_cursor_tells_the_language_it_is_in(self):
        frame, path = self.open("page.php", SOURCE)
        self.assertEqual("php", frame.editors.status()["here"])
        frame.editors.command("cursor-goto-line 3:8")
        self.assertTrue(pump_until(lambda: frame.editors.status()["here"] == "sql", timeout=5), frame.editors.status())
        self.assertEqual("php", frame.editors.status()["mode"], "the mode of the file does not change")
        frame.editors.command("cursor-goto-line 6:3")
        self.assertTrue(pump_until(lambda: frame.editors.status()["here"] == "html", timeout=5), frame.editors.status())
        frame.editors.command("cursor-goto-line 9:2")
        self.assertTrue(pump_until(lambda: frame.editors.status()["here"] == "php", timeout=5), frame.editors.status())

    def test_the_status_line_names_the_language_at_the_cursor(self):
        frame, path = self.open("page.php", SOURCE)
        frame.editors.command("cursor-goto-line 3:8")
        self.assertTrue(pump_until(lambda: "php > sql" in frame.position.get_text(), timeout=5), frame.position.get_text())
        frame.editors.command("cursor-goto-line 9:2")
        self.assertTrue(pump_until(lambda: ">" not in frame.position.get_text(), timeout=5), frame.position.get_text())
        self.assertIn("php", frame.position.get_text())

    def test_a_part_is_coloured_by_the_lexer_of_its_language(self):
        frame, path = self.open("page.php", SOURCE)
        style = lambda marker, inside=0: frame.editors.style_now(path, self.offset_of(SOURCE, marker, inside))  # noqa: E731
        self.assertEqual("embedded:keyword", style("SELECT"), "Howl's own lexer of the sql mode")
        self.assertEqual("embedded:html_tag", style("<link", 1), "Howl's own lexer of the html mode")
        self.assertEqual("variable", style("{$table}", 1), "the PHP of the interpolation has the colours of PHP")
        self.assertEqual("variable", style("$x"))

    def test_the_colours_of_a_part_follow_a_typed_change(self):
        frame, path = self.open("page.php", SOURCE)
        self.assertTrue(frame.editors.insert_before(path, 3, "-- a comment line\n"))
        text = frame.editors.text(path)
        frame._follow_syntax(frame.editors.status(), path)
        select = self.offset_of(text, "SELECT")
        self.assertTrue(pump_until(lambda: frame.editors.mode_at(path, select) == "sql", timeout=20))
        self.assertTrue(pump_until(lambda: frame.editors.style_now(path, select) == "embedded:keyword", timeout=20),
                        frame.editors.style_now(path, select))
        self.assertEqual("sql", frame.editors.mode_at(path, self.offset_of(text, "a comment line")))

    # --------------------------------------------------------------------------------------------- the templates

    def state(self, frame, path):
        return frame.editors.template_state(path) or {}

    def ask(self, frame, path, line, column):
        frame.editors.command(f"cursor-goto-line {line}:{column}")
        pump_until(lambda: False, timeout=0.4)
        send_keys(frame, "ctrl+space")
        pump_until(lambda: self.state(frame, path).get("popup") is not None, timeout=3)
        popup = self.state(frame, path).get("popup")
        if popup is not None:
            send_keys(frame, "Escape")
            pump_until(lambda: self.state(frame, path).get("popup") is None, timeout=3)
        return popup

    def test_ctrl_space_offers_the_templates_of_the_language_at_the_cursor(self):
        frame, path = self.open("triggers.php", TRIGGERS)
        self.assertEqual("select", self.ask(frame, path, 3, 4), "sel in the SQL part")
        self.assertEqual("div", self.ask(frame, path, 7, 3), "di in the HTML part")
        self.assertEqual("foreach", self.ask(frame, path, 10, 3), "fo in the PHP of the file")

    def test_the_templates_of_the_file_are_not_offered_in_a_part_nor_those_of_a_part_in_the_file(self):
        frame, path = self.open("triggers.php", TRIGGERS)
        self.assertIsNone(self.ask(frame, path, 4, 3), "foreach is PHP's: not offered in the SQL part")
        self.assertIsNone(self.ask(frame, path, 8, 4), "select is SQL's: not offered in the HTML part")

    # ---------------------------------------------------------------------------------------------- the mouse

    def wait_for_marks(self, frame, path, marks):
        self.assertTrue(pump_until(lambda: (frame.editors.pointer_state(path) or {}).get("marks") == marks, timeout=5),
                        f"the marks are {frame.editors.pointer_state(path)}, not {marks}")

    def point(self, frame, path, line, marker, inside=1):
        text = SOURCE.split("\n")[line - 1]
        point = editor_point(frame, path, line, text.index(marker) + inside)
        self.assertIsNotNone(point, f"no character of {marker!r} on line {line}")
        return point

    def test_a_reference_in_a_part_of_markup_is_underlined_and_a_click_follows_it(self):
        frame, path = self.open("page.php", SOURCE)
        self.assertTrue(move_mouse(frame, self.point(frame, path, 6, "style.css", 3)))
        column = SOURCE.split("\n")[5].index("style.css")
        self.wait_for_marks(frame, path, [(6, column + 1, column + 1 + len("style.css"))])
        self.assertEqual("html", frame.pointers.place.mode, "the editor tells the language at the mouse")
        self.assertEqual("php", frame.pointers.place.host)
        css = os.path.join(self.folder, "style.css")
        self.assertTrue(click_mouse(frame, self.point(frame, path, 6, "style.css", 3), modifiers=("ctrl",)))
        self.assertTrue(pump_until(lambda: frame.area.current_path() == css, timeout=10), frame.area.current_path())

    def test_a_reference_to_a_file_that_is_not_there_is_not_underlined(self):
        frame, path = self.open("page.php", SOURCE)
        self.assertTrue(move_mouse(frame, self.point(frame, path, 7, "gone.css", 3)))
        pump_until(lambda: False, timeout=0.6)
        self.assertIsNone(frame.editors.pointer_state(path))

    def test_the_same_text_in_a_part_of_another_language_is_no_reference(self):
        text = '<?php\n$q = <<<SQL\nSELECT \'<a href="style.css">\' FROM t;\nSQL;\n'
        frame, path = self.open("other.php", text)
        point = editor_point(frame, path, 3, text.split("\n")[2].index("style.css") + 3)
        self.assertIsNotNone(point)
        self.assertTrue(move_mouse(frame, point))
        pump_until(lambda: False, timeout=0.6)
        self.assertIsNone(frame.editors.pointer_state(path))
        self.assertEqual("sql", frame.pointers.place.mode)

    def test_the_paths_of_the_php_are_still_links_next_to_the_parts(self):
        text = '<?php\n$q = <<<SQL\nSELECT 1\nSQL;\n$css = file_get_contents(__DIR__ . "/style.css");\n'
        frame, path = self.open("paths.php", text)
        column = text.split("\n")[4].index('"/style.css"') + 4
        point = editor_point(frame, path, 5, column)
        self.assertIsNotNone(point)
        self.assertTrue(move_mouse(frame, point))
        self.assertTrue(pump_until(lambda: bool((frame.editors.pointer_state(path) or {}).get("marks")), timeout=5))
        self.assertEqual("php", frame.pointers.place.mode)

    # -------------------------------------------------------------------------------------- the checks and menus

    def test_a_check_of_the_language_of_a_part_reports_its_line_of_the_file(self):
        frame, path = self.open("data.php", JSON_PART)
        frame.refresh_problems(path)
        self.assertTrue(pump_until(lambda: len(frame.problems_store) > 0, timeout=10))
        rows = [(row[1], row[2]) for row in frame.problems_store]
        self.assertEqual(1, len(rows), rows)
        self.assertIn("json-syntax", rows[0][0])
        self.assertTrue(rows[0][1].endswith("data.php:4:7"), rows[0][1])

    def test_the_menu_of_an_element_works_in_a_part_of_markup(self):
        frame, path = self.open("page.php", SOURCE)
        frame.editors.command("cursor-goto-line 6:5")
        self.assertTrue(pump_until(lambda: frame.editors.status()["here"] == "html", timeout=5))
        frame.show_xml_menu(40, 40)
        try:
            pump_until(lambda: False, timeout=0.3)
            self.assertTrue(any("link" in entry for entry in frame._xml_texts), frame._xml_texts)
            self.assertTrue(any(entry.endswith("page.php:6:1") for entry in frame._xml_texts),
                            "the location is a line of the file")
        finally:
            frame._xml_popover.popdown()  # a popup that is still shown when the window is closed makes GDK complain
            pump_until(lambda: False, timeout=0.2)

    def test_the_menu_of_an_element_is_not_offered_in_the_php_or_a_part_that_is_no_markup(self):
        frame, path = self.open("page.php", SOURCE)
        frame.editors.command("cursor-goto-line 3:8")
        self.assertTrue(pump_until(lambda: frame.editors.status()["here"] == "sql", timeout=5))
        frame._xml_texts = []
        frame.show_xml_menu(40, 40)
        self.assertEqual([], frame._xml_texts)


if __name__ == "__main__":
    unittest.main()
