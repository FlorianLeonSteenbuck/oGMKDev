"""Languages inside languages: the parts of a file that are written in another language than the file (the text of a PHP
heredoc named SQL, HTML, JS ...). No window is needed: the parts are found with the real heredoc scanner and the real rule of a PHP
interpolation, and everything the editor and the frame do for a file of a language they do for a part of that language.

The colours of a part are made in Howl (howl/spec/syntax_spans_spec.moon); the same, in a real frame with a real pointer and real
keys, is in test_ui_frame_parts.py.
"""

import unittest

from ogmkdev import diagnostics, injection, languages, syntax, templates, todos
from ogmkdev.frame.howl import pointer_event
from ogmkdev.frame.things import definitions_at, file_links_at
from ogmkdev.index import Symbol
from ogmkdev.kit.interact import Place

PAGE = (
    "<?php\n"                                            # 1
    "$q = <<<SQL\n"                                      # 2
    "SELECT * FROM {$table} WHERE id = $id;\n"           # 3
    "    -- note\n"                                      # 4
    "SQL;\n"                                             # 5
    "$page = <<<'HTML'\n"                                # 6
    "<a href=\"style.css\">x</a>\n"                      # 7
    "HTML;\n"                                            # 8
    "$plain = <<<EOT\n"                                  # 9
    "just text, $name\n"                                 # 10
    "EOT;\n"                                             # 11
)


class LabelTests(unittest.TestCase):
    def test_a_label_that_names_a_language_is_that_language(self):
        self.assertEqual(("sql", "sql", None), injection.language_for_label("SQL"))
        self.assertEqual(("html", "html", None), injection.language_for_label("html"))
        self.assertEqual(("javascript", "ecmascript", None), injection.language_for_label("JS"))
        self.assertEqual(("css", "scss", None), injection.language_for_label("SCSS"))
        self.assertEqual(("json", "json", None), injection.language_for_label("JSON"))

    def test_a_label_of_a_database_names_its_dialect(self):
        self.assertEqual(("sql", "sql", "mysql"), injection.language_for_label("MYSQL"))
        self.assertEqual(("sql", "sql", "postgresql"), injection.language_for_label("PGSQL"))
        self.assertEqual(("sql", "sql", "mssql"), injection.language_for_label("TSQL"))

    def test_a_marker_around_the_name_does_not_hide_it(self):
        for label in ("EOSQL", "SQL2", "SQL_QUERY", "END_SQL", "sql_statement"):
            self.assertEqual("sql", injection.language_for_label(label)[0], label)
        self.assertEqual("html", injection.language_for_label("HTML_TEMPLATE")[0])

    def test_a_label_that_names_no_language_or_two_names_none(self):
        for label in ("EOT", "EOF", "TEXT", "HEREDOC", "DATA", "SQL_HTML", "FOO"):
            self.assertIsNone(injection.language_for_label(label), label)

    def test_a_heredoc_named_php_is_no_part_of_another_language(self):
        self.assertIsNone(injection.language_for_label("PHP"))


class RegionTests(unittest.TestCase):
    def setUp(self):
        self.regions = injection.regions(PAGE, "php")

    def test_each_heredoc_or_nowdoc_with_a_language_name_is_a_part_in_order(self):
        self.assertEqual([("sql", "SQL", 3), ("html", "HTML", 7)], [(r.mode, r.label, r.line) for r in self.regions])

    def test_a_part_is_made_of_the_lines_between_the_opening_and_the_closing_line(self):
        sql = self.regions[0]
        self.assertEqual("SELECT * FROM {$table} WHERE id = $id;\n    -- note\n", PAGE[sql.start:sql.end])
        html = self.regions[1]
        self.assertEqual('<a href="style.css">x</a>\n', PAGE[html.start:html.end])

    def test_the_php_of_a_heredoc_is_made_of_holes_found_by_the_rule_of_an_interpolation(self):
        sql = self.regions[0]
        self.assertEqual(["{$table}", "$id"], [PAGE[first:last] for first, last in sql.holes])

    def test_a_nowdoc_has_no_holes(self):
        self.assertEqual((), self.regions[1].holes)
        nowdoc = injection.regions("<?php\n$x = <<<'SQL'\nSELECT $id\nSQL;\n", "php")[0]
        self.assertEqual((), nowdoc.holes)

    def test_an_escaped_dollar_is_text(self):
        part = injection.regions("<?php\n$x = <<<SQL\nSELECT '\\$id', $real\nSQL;\n", "php")[0]
        self.assertEqual(["$real"], ["<?php\n$x = <<<SQL\nSELECT '\\$id', $real\nSQL;\n"[a:b] for a, b in part.holes])

    def test_a_heredoc_with_another_name_or_no_text_is_no_part(self):
        self.assertEqual([], injection.regions("<?php\n$a = <<<EOT\ntext\nEOT;\n$b = <<<SQL\nSQL;\n", "php"))

    def test_a_file_that_holds_no_parts_has_none(self):
        self.assertEqual([], injection.regions(PAGE, "python"))
        self.assertEqual([], injection.regions("", "php"))

    def test_a_closing_marker_that_is_indented_ends_the_part_at_its_line(self):
        source = "<?php\nfunction f() {\n    return <<<SQL\n        SELECT 1\n        SQL;\n}\n"
        part = injection.regions(source, "php")[0]
        self.assertEqual("        SELECT 1\n", source[part.start:part.end])

    def test_the_part_at_an_offset_is_none_in_a_hole_and_outside(self):
        sql = self.regions[0]
        table = PAGE.index("{$table}")
        self.assertIs(sql, injection.region_at(self.regions, PAGE.index("SELECT")))
        self.assertIsNone(injection.region_at(self.regions, table), "the PHP of a hole is of the file")
        self.assertIs(sql, injection.region_at(self.regions, table + len("{$table}")))
        self.assertIsNone(injection.region_at(self.regions, PAGE.index("$q")))
        self.assertIsNone(injection.region_at(self.regions, PAGE.index("just text")), "EOT names no language")

    def test_the_text_of_a_part_has_names_in_the_place_of_the_php(self):
        sql = self.regions[0]
        text = sql.text(PAGE)
        self.assertEqual(len(PAGE[sql.start:sql.end]), len(text))
        self.assertEqual("SELECT * FROM xxxxxxxa WHERE id = xxb;\n    -- note\n", text)

    def test_two_holes_are_never_the_same_name(self):
        part = injection.regions('<?php\n$h = <<<HTML\n<p id="a-{$x}"></p><p id="a-{$y}"></p>\nHTML;\n', "php")[0]
        text = part.text('<?php\n$h = <<<HTML\n<p id="a-{$x}"></p><p id="a-{$y}"></p>\nHTML;\n')
        self.assertEqual('<p id="a-xxxa"></p><p id="a-xxxb"></p>\n', text)

    def test_a_part_of_json_has_digits_for_names(self):
        source = '<?php\n$j = <<<JSON\n{"n": $count}\nJSON;\n'
        part = injection.regions(source, "php")[0]
        self.assertEqual('{"n": 111110}\n', part.text(source, "1"))

    def test_the_languages_a_file_can_hold_are_those_of_the_labels(self):
        found = injection.part_languages("php")
        self.assertEqual(("sql", None), found["sql"])
        self.assertEqual(("ecmascript", None), found["javascript"])
        self.assertEqual({}, injection.part_languages("python"))

    def test_the_php_around_the_heredocs_has_no_text_of_theirs(self):
        text = injection.host_text(PAGE, "php")
        self.assertEqual(len(PAGE), len(text))
        self.assertEqual(PAGE.count("\n"), text.count("\n"))
        self.assertNotIn("SELECT", text)
        self.assertNotIn("just text", text, "the body of every heredoc is a string")
        self.assertIn("$q = <<<SQL", text)


class SyntaxRowTests(unittest.TestCase):
    def rows(self, source, mode="php"):
        # the tokenizer that the php mode of Howl has (syntax.MODE_LANGUAGES)
        return syntax.howl_spans(syntax.language_for("php", "page.php"), source, None, mode)

    def test_a_part_is_a_span_of_its_mode_with_the_php_of_its_holes_after_it(self):
        spans = self.rows("<?php\n$q = <<<SQL\nSELECT {$t} 1\nSQL;\n")
        parts = [span for span in spans if span[2].startswith("@")]
        self.assertEqual(["@sql"], [span[2] for span in parts])
        start, stop, _ = parts[0]
        holes = [span for span in spans if start <= span[0] < stop and not span[2].startswith("@")]
        self.assertTrue(holes, "the interpolation has its PHP colours inside the part")
        self.assertEqual(["operator", "variable", "operator"], [style for _a, _b, style in holes])

    def test_no_text_of_the_file_outside_the_parts_is_in_them(self):
        spans = self.rows("<?php\n$q = <<<SQL\nSELECT 1\nSQL;\n$x = 1;\n")
        part = [span for span in spans if span[2].startswith("@")][0]
        outside = [span for span in spans if not span[2].startswith("@") and not part[0] <= span[0] < part[1]]
        self.assertTrue(all(span[1] <= part[0] or span[0] >= part[1] for span in outside))

    def test_a_file_without_a_mode_or_parts_has_the_colours_of_its_language_only(self):
        source = "<?php\n$q = <<<SQL\nSELECT 1\nSQL;\n"
        self.assertFalse([span for span in syntax.howl_spans("howl-php", source) if span[2].startswith("@")])
        self.assertFalse([span for span in self.rows("<?php\n$q = 1;\n") if span[2].startswith("@")])

    def test_the_rows_of_a_part_are_in_bytes(self):
        spans = self.rows("<?php\n$q = <<<SQL\nSELECT 'é' 1\nSQL;\n")
        start, stop, _ = [span for span in spans if span[2].startswith("@")][0]
        text = "<?php\n$q = <<<SQL\nSELECT 'é' 1\nSQL;\n".encode()
        self.assertEqual("SELECT 'é' 1\n".encode(), text[start - 1:stop - 1])


class TemplateRowTests(unittest.TestCase):
    def test_the_templates_of_the_languages_of_the_parts_follow_in_sections_by_mode(self):
        rows = templates.part_rows("php", PAGE)
        sections = [line for line in rows.split("\n") if line.startswith("@")]
        self.assertIn("@sql", sections)
        self.assertIn("@html", sections)
        self.assertEqual(sorted(sections), sections)

    def test_a_section_has_the_templates_of_its_language_and_no_other(self):
        rows = templates.part_rows("php", "").split("\n")
        sql = rows[rows.index("@sql") + 1:]
        sql = sql[:next((i for i, line in enumerate(sql) if line.startswith("@")), len(sql))]
        triggers = [row.split("\t")[0] for row in sql]
        self.assertIn("select", triggers)
        self.assertNotIn("foreach", triggers, "the templates of PHP are not those of its SQL")

    def test_the_dialect_a_part_names_picks_the_templates_of_that_dialect(self):
        source = "<?php\n$q = <<<MYSQL\nSELECT 1\nMYSQL;\n"
        plain = templates.part_rows("php", "")
        named = templates.part_rows("php", source)
        self.assertEqual(plain.count("@sql"), named.count("@sql"))

    def test_a_file_that_holds_no_parts_has_no_sections(self):
        self.assertEqual("", templates.part_rows("python", PAGE))

    def test_the_configured_templates_of_a_file_are_not_in_the_sections(self):
        self.assertNotIn("mine", templates.part_rows("php", ""))


class DiagnosticsTests(unittest.TestCase):
    def found(self, source):
        return diagnostics.analyze(source, languages.detect("page.php"))

    def test_a_part_is_checked_as_a_file_of_its_language_at_the_line_of_the_file(self):
        found = self.found('<?php\n$j = <<<JSON\n{"a": 1,\n "b": }\nJSON;\n')
        self.assertEqual([("json-syntax", 4)], [(item.code, item.line) for item in found])

    def test_the_php_in_a_part_is_a_name_and_no_error(self):
        source = '<?php\n$j = <<<JSON\n{"n": $count, "s": "{$name}"}\nJSON;\n$c = <<<JS\nconst x = {$value};\nJS;\n'
        self.assertEqual([], self.found(source))

    def test_a_duplicate_id_names_the_line_of_the_file(self):
        found = self.found('<?php\n$h = <<<HTML\n<div id="a"></div>\n<div id="a"></div>\nHTML;\n')
        self.assertEqual([("duplicate-id", 4)], [(item.code, item.line) for item in found])
        self.assertIn("first at line 3", found[0].message)

    def test_ids_with_the_php_of_different_holes_are_no_duplicates(self):
        source = '<?php\n$h = <<<HTML\n<p id="x-{$a}"></p><p id="x-{$b}"></p>\nHTML;\n'
        self.assertEqual([], self.found(source))

    def test_a_javascript_part_is_parsed_as_javascript(self):
        found = self.found("<?php\n$c = <<<JS\nlet = ;\nJS;\n")
        self.assertEqual([("js-syntax", 3)], [(item.code, item.line) for item in found])

    def test_a_heredoc_of_no_language_is_no_part(self):
        self.assertEqual([], self.found('<?php\n$j = <<<EOT\n{"a": }\nEOT;\n'))

    def test_the_severity_of_a_check_in_a_part_is_set_like_that_of_a_file(self):
        from ogmkdev.editorconfig import EditorSettings

        settings = EditorSettings(custom={"ogmkdev_diagnostic_json_syntax": "hint"})
        found = diagnostics.analyze('<?php\n$j = <<<JSON\n{"a": }\nJSON;\n', languages.detect("page.php"), settings)
        self.assertEqual([("json-syntax", "hint")], [(item.code, item.severity) for item in found])

    def test_the_diagnostics_of_the_file_itself_are_not_changed(self):
        found = self.found("<?php\n$x = ;\n")
        self.assertEqual(["php-syntax"], [item.code for item in found])


class TodoTests(unittest.TestCase):
    KEYWORDS = todos.parse_keywords(todos.DEFAULT_KEYWORDS)

    def found(self, source):
        return [(todo.line, todo.keyword) for todo in todos.todos_in_text("page.php", source, self.KEYWORDS)]

    def test_a_part_has_the_comments_of_its_language(self):
        source = ("<?php\n// TODO: php\n$q = <<<SQL\nSELECT 1; -- FIXME: sql\nSQL;\n$h = <<<HTML\n<!-- NOTE: html -->\nHTML;\n"
                  "$c = <<<JS\n// HACK: js\nJS;\n")
        self.assertEqual([(2, "TODO"), (4, "FIXME"), (7, "NOTE"), (10, "HACK")], self.found(source))

    def test_a_line_of_a_heredoc_that_looks_like_a_php_comment_is_text(self):
        self.assertEqual([], self.found("<?php\n$e = <<<EOT\n// TODO: not a comment\nEOT;\n"))

    def test_the_comments_after_a_heredoc_with_an_apostrophe_are_found(self):
        source = "<?php\n$e = <<<EOT\nit's text\nEOT;\n// TODO: after\n"
        self.assertEqual([(5, "TODO")], self.found(source))

    def test_a_part_that_is_markup_has_no_strings_in_its_text(self):
        source = "<?php\n$h = <<<HTML\n<p>it's here</p> <!-- NOTE: after an apostrophe -->\nHTML;\n"
        self.assertEqual([(3, "NOTE")], self.found(source))

    def test_the_marks_of_a_part_are_at_the_columns_of_the_file(self):
        marks = todos.todo_marks("page.php", "<?php\n$q = <<<SQL\nSELECT 1; -- FIXME: sql\nSQL;\n", self.KEYWORDS)
        self.assertEqual([(3, 14, 19, "todo-fixme", "FIXME: sql")], marks)


class PlaceTests(unittest.TestCase):
    ROW = "hover\t/p/page.php\t3\t8\t8\t14\t100\t50\t0\t0\t\tSELECT\tSELECT * FROM t\t{mode}\t{host}"

    def event(self, mode="sql", host="php"):
        return pointer_event(self.ROW.format(mode=mode, host=host))

    def test_the_row_of_the_editor_tells_the_language_at_the_place_and_the_language_of_the_file(self):
        place = self.event().place
        self.assertEqual(("sql", "php"), (place.mode, place.host))
        self.assertTrue(place.embedded)
        self.assertEqual("sql", place.language_mode)

    def test_a_place_of_the_language_of_the_file_is_not_embedded(self):
        place = self.event("php", "php").place
        self.assertFalse(place.embedded)
        self.assertEqual("php", place.language_mode)

    def test_a_row_without_the_modes_has_a_place_that_is_not_embedded(self):
        row = "hover\t/p/page.php\t3\t8\t8\t14\t100\t50\t0\t0\t\tSELECT\tSELECT * FROM t"
        place = pointer_event(row).place
        self.assertEqual(("", ""), (place.mode, place.host))
        self.assertFalse(place.embedded)

    def test_a_place_without_the_language_of_the_file_is_not_embedded(self):
        self.assertFalse(Place(mode="sql").embedded)


def _symbol(name, kind, file, line=3):
    return Symbol(name, kind, file, line, 1)


class FakeIndex:
    def __init__(self, *symbols):
        self.symbols = symbols

    def definitions(self, name):
        return [symbol for symbol in self.symbols if symbol.name.lower() == name.lower()]


class Host:
    """What the frame does for the things; the providers do not call it here."""


class ProviderTests(unittest.TestCase):
    HTML = '<a href="style.css">x</a>'

    def links(self, enabled=True):
        self.asked = []

        def markup_enabled(path, mode=None):
            self.asked.append((path, mode))
            return enabled

        return file_links_at(markup_enabled, Host())

    def place(self, **more):
        fields = dict(path="/p/page.php", line=7, column=14, word="style", word_start=10, word_end=15, text=self.HTML,
                      mode="html", host="php")
        fields.update(more)
        return Place(**fields)

    def test_a_reference_in_a_part_of_markup_is_a_link_next_to_the_file_whatever_the_file_is(self):
        found = self.links()(self.place())
        self.assertEqual(["/p/style.css"], [link.target for link in found])
        self.assertEqual([("/p/page.php", "html")], self.asked, "markup applies by the language of the part")

    def test_a_reference_in_a_part_that_is_not_markup_is_no_link(self):
        for mode in ("sql", "javascript", "json"):
            self.assertEqual([], self.links()(self.place(mode=mode)), mode)

    def test_the_php_of_a_file_has_no_references_of_markup(self):
        self.assertEqual([], self.links(False)(self.place(mode="php")))

    def test_the_setting_that_switches_the_inspection_off_applies_to_a_part_too(self):
        self.assertEqual([], self.links(False)(self.place()))

    def test_the_paths_of_a_php_file_are_not_looked_for_in_a_part_of_another_language(self):
        text = 'echo file_get_contents(__DIR__ . "/style.css");'
        column = text.index("style") + 2
        found = self.links()(self.place(mode="sql", text=text, column=column))
        self.assertEqual([], found)

    def test_a_word_in_a_part_is_asked_of_the_index_for_the_declarations_of_that_language_only(self):
        index = FakeIndex(_symbol("users", "class", "/p/src/Users.php"), _symbol("users", "function", "/p/lib/users.sql"),
                          _symbol("users", "function", "/p/js/users.js"))
        provide = definitions_at(lambda: index, lambda path, mode=None: True, Host())
        sql = provide(Place(path="/p/page.php", word="users", mode="sql", host="php"))
        self.assertEqual(["/p/lib/users.sql"], [s.file for s in sql[0].symbols])
        script = provide(Place(path="/p/page.php", word="users", mode="javascript", host="php"))
        self.assertEqual(["/p/js/users.js"], [s.file for s in script[0].symbols])
        php = provide(Place(path="/p/page.php", word="users", mode="php", host="php"))
        self.assertEqual(3, len(php[0].symbols), "the language of the file is asked as before")

    def test_a_word_in_a_part_that_the_language_does_not_declare_is_nothing(self):
        index = FakeIndex(_symbol("users", "class", "/p/src/Users.php"))
        provide = definitions_at(lambda: index, lambda path, mode=None: True, Host())
        self.assertEqual([], provide(Place(path="/p/page.php", word="users", mode="sql", host="php")))

    def test_the_ids_of_markup_are_declarations_in_a_part_of_markup(self):
        index = FakeIndex(_symbol("box", "id", "/p/index.html"), _symbol("box", "class", "/p/src/Box.php"))
        provide = definitions_at(lambda: index, lambda path, mode=None: mode == "html", Host())
        found = provide(Place(path="/p/page.php", word="box", mode="html", host="php"))
        self.assertEqual(["/p/index.html"], [s.file for s in found[0].symbols])
        plain = provide(Place(path="/p/page.php", word="box"))
        self.assertEqual(["/p/src/Box.php"], [s.file for s in plain[0].symbols], "the PHP of the file has no ids of markup")


if __name__ == "__main__":
    unittest.main()
