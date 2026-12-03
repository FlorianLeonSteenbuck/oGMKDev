"""The Python ports of Howl's MoonScript lexers (ogmkdev/lexers): the lexer of each Howl mode, the Howl mode of each file
extension, the base mode of a template, and the tokens of the ports that the editor colours with."""

import unittest

from ogmkdev.lexers import (baredown_lexer, coffeescript_lexer, cython_lexer, erb_lexer, haml_lexer, jade_lexer,
                            markdown_lexer, modes)


def pairs(tokens, source):
    """The (kind, text) pairs of the tokens of source."""
    return [(token.kind, source[token.start:token.end]) for token in tokens]


class ModesTests(unittest.TestCase):
    def test_each_registered_mode_has_its_lexer(self):
        for mode in modes._LEXERS:
            self.assertIsNotNone(modes.lexer_for_mode(mode), mode)

    def test_a_mode_without_a_lexer_here_has_none(self):
        self.assertIsNone(modes.lexer_for_mode("json"))
        self.assertIsNone(modes.lexer_for_mode("etlua"))  # etlua has no Howl mode name
        self.assertIsNone(modes.lexer_for_mode("erb"))  # erb and jinja2 take the lexer of their base

    def test_the_extensions_name_their_modes_in_any_case(self):
        self.assertEqual("gherkin", modes.mode_for_extension("feature"))
        self.assertEqual("cython", modes.mode_for_extension("PYX"))
        self.assertEqual("litcoffeescript", modes.mode_for_extension("litcoffee"))
        self.assertEqual("mail-mode", modes.mode_for_extension("eml"))
        self.assertIsNone(modes.mode_for_extension("xyz"))

    def test_the_base_of_a_template_is_named_by_its_file_name(self):
        self.assertEqual("html", modes.base_for("erb", "index.html.erb"))
        self.assertEqual("javascript", modes.base_for("erb", "app.js.erb"))
        self.assertEqual("html", modes.base_for("erb", "notes.erb"))
        self.assertEqual("html", modes.base_for("jinja2", "page.html.j2"))
        self.assertEqual("html", modes.base_for("etlua", "feed.xml.etlua"))
        self.assertIsNone(modes.base_for("php", "index.php"))


class PortTests(unittest.TestCase):
    def test_markdown_colours_a_fenced_block_with_the_lexer_of_its_language(self):
        source = "```python\nx = 1\n```\n"
        found = pairs(markdown_lexer.tokenize(source), source)
        self.assertIn(("special", "python"), found)
        self.assertIn(("identifier", "x"), found)
        self.assertIn(("number", "1"), found)

    def test_coffeescript_reads_a_slash_after_an_operator_as_a_regex(self):
        source = "r = /ab+c/g\n"
        self.assertIn(("regex", "/ab+c/"), pairs(coffeescript_lexer.tokenize(source), source))

    def test_coffeescript_reads_a_slash_after_a_number_as_division(self):
        source = "x = 1 / 2\n"
        found = pairs(coffeescript_lexer.tokenize(source), source)
        self.assertIn(("operator", "/"), found)
        self.assertNotIn("regex", [kind for kind, _ in found])

    def test_litcoffeescript_colours_the_indented_code_only(self):
        source = "Text\n\n    x = 1\n"
        self.assertEqual([("identifier", "x"), ("operator", "="), ("number", "1")],
                         pairs(coffeescript_lexer.tokenize_literate(source), source))

    def test_cython_colours_a_cpdef_declaration(self):
        source = "cpdef double norm(double a):\n    return a\n"
        found = pairs(cython_lexer.tokenize(source), source)
        self.assertIn(("keyword", "cpdef"), found)
        self.assertIn(("type", "double"), found)
        self.assertIn(("fdecl", "norm"), found)

    def test_erb_colours_a_tag_and_its_ruby(self):
        source = "<%= user.name %>"
        self.assertEqual([("operator", "<%="), ("identifier", "user"), ("operator", "."), ("identifier", "name"),
                          ("operator", "%>")], pairs(erb_lexer.tokenize(source), source))

    def test_erb_colours_its_text_in_the_base_named_for_it(self):
        source = "let x;"
        self.assertIn(("keyword", "let"), pairs(erb_lexer.tokenize(source, "javascript"), source))
        self.assertNotIn(("keyword", "let"), pairs(erb_lexer.tokenize(source, "html"), source))

    def test_haml_colours_an_element_and_its_ruby(self):
        source = "%p= name\n"
        self.assertEqual([("haml_element", "%p"), ("operator", "="), ("identifier", "name")],
                         pairs(haml_lexer.tokenize(source), source))

    def test_jade_colours_an_element_and_its_code(self):
        source = "p= name\n"
        self.assertEqual([("jade_element", "p"), ("operator", "="), ("identifier", "name")],
                         pairs(jade_lexer.tokenize(source), source))

    def test_baredown_colours_a_heading_and_a_bold_span(self):
        source = "= Title\n- item **bold**\n"
        found = pairs(baredown_lexer.tokenize(source), source)
        self.assertIn(("marker", "="), found)
        self.assertIn(("heading", " Title"), found)
        self.assertIn(("bold", "**bold**"), found)


if __name__ == "__main__":
    unittest.main()
