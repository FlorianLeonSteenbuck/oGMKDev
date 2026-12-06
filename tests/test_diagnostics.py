import unittest

from ogmkdev import diagnostics as D
from ogmkdev.languages import Detection


class DiagnosticsTests(unittest.TestCase):
    def test_php_mismatched_heredoc_label_is_an_error_with_position(self):
        text = "<?php\n$s = <<<HEREDOC\nhello\nENDDOC;\n"
        found = D.analyze(text, Detection("php", "8.4", None, "extension"))
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].line, found[0].column, found[0].severity), (2, 6, "error"))
        self.assertEqual(found[0].code, "heredoc-unterminated")

    def test_valid_php_has_no_diagnostics(self):
        text = "<?php\n$s = <<<T\n  ok\n  T;\n"
        self.assertEqual(D.analyze(text, Detection("php", "8.4", None, "extension")), [])

    def test_mustache_php_layer_is_not_scanned_as_php(self):
        text = "<?php\n$s = <<<T\nx\nENDDOC;\n"
        self.assertEqual(D.analyze(text, Detection("html", None, "mustache", "compound")), [])

    def test_sql_engine_checks_follow_dialect(self):
        text = "CREATE TABLE t (id INT) ENGINE=Btrfs;\nCREATE TABLE u (id INT) ENGINE=InnoDB;\n"
        mysql = D.analyze(text, Detection("sql", "mysql", None, "compound"))
        self.assertEqual([d.code for d in mysql], ["sql-unknown_engine"])
        pg = D.analyze(text, Detection("sql", "postgresql", None, "compound"))
        self.assertEqual([d.code for d in pg], ["sql-not_supported"])
        self.assertIn("InnoDB", "".join(d.message for d in pg))

    def test_summary(self):
        self.assertEqual(D.summary([]), "no diagnostics")
        found = D.analyze("<?php <<<X\n", Detection("php", "8.4", None, "extension"))
        self.assertIn("1 error(s)", D.summary(found))


class HintPlaceTests(unittest.TestCase):
    """Where the editor underlines a finding: the identifier at its column, and always inside the text (Howl takes no mark beyond
    the end of the text, and a hint that is beyond it makes the editor drop all the hints of the file)."""

    def place(self, text, line, column):
        return D.hint_place(text.split("\n"), line, column)

    def test_the_identifier_at_the_column_is_underlined(self):
        self.assertEqual((2, 6, 9), self.place("<?php\n$x = foo(1);\n", 2, 6))
        self.assertEqual((2, 1, 3), self.place("<?php\n$x = foo(1);\n", 2, 1), "the $ is part of a variable")

    def test_a_character_that_is_no_identifier_is_one_column(self):
        self.assertEqual((2, 4, 5), self.place("<?php\n$x = foo(1);\n", 2, 4))

    def test_a_finding_in_the_middle_of_the_text_is_where_it_is(self):
        self.assertEqual((2, 1, 2), self.place("<?php\n\nfoo;\n", 2, 1), "an empty line gets one column")

    def test_a_finding_after_the_last_character_of_the_last_line_underlines_that_character(self):
        self.assertEqual((2, 7, 8), self.place("<?php\n$x = 1;", 2, 20), "the ';' is the last character of the line")
        self.assertEqual((2, 7, 8), self.place("<?php\n$x = 1;", 2, 8), "one column after it is still the last character")
        self.assertEqual((2, 6, 7), self.place("<?php\n$x = 1;", 2, 6))

    def test_a_finding_on_the_empty_line_after_the_final_line_break_goes_to_the_line_before(self):
        # "<?php\n$x = 1\n" ends with an empty line; a missing ';' is reported there and the mark must not go beyond the text
        text = "<?php\n$x = 1\n"
        self.assertEqual((2, 6, 7), self.place(text, 3, 1))

    def test_empty_lines_at_the_end_are_passed(self):
        text = "<?php\n$x = 1\n\n\n"
        self.assertEqual((2, 6, 7), self.place(text, 5, 1))

    def test_a_text_of_nothing_but_line_breaks_keeps_the_hint_on_its_first_line(self):
        self.assertEqual((1, 1, 2), self.place("\n", 2, 1))

    def test_windows_line_breaks_are_not_characters_of_the_line(self):
        text = "<?php\r\n$x = 1\r\n"
        self.assertEqual((2, 6, 7), self.place(text, 3, 1))

    def test_the_hint_is_never_beyond_the_text(self):
        """Every place, for every finding that a text can have: the end column is at most the length of the line plus one,
        for the last line; this is what Howl accepts as a mark."""
        for text in ("<?php\n$x = 1\n", "<?php\n$x = 1", "\n", "a", "", "a\n\nb\n\n"):
            lines = text.split("\n")
            for number in range(1, len(lines) + 1):
                for column in range(1, 12):
                    line, start, end = D.hint_place(lines, number, column)
                    self.assertTrue(1 <= line <= len(lines), (text, number, column))
                    if number == len(lines):
                        size = max(1, len(lines[line - 1].rstrip("\r")))
                        self.assertLessEqual(end, size + 1, (text, number, column, line, start, end))
                        self.assertLess(start, end)


if __name__ == "__main__":
    unittest.main()
