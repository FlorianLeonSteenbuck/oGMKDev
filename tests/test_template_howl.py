import unittest

from ogmkdev import templates


class HowlRowsTest(unittest.TestCase):
    def test_one_row_per_template_with_the_body_and_the_description_escaped(self):
        registry = templates.TemplateRegistry([
            templates.Template("if", "php", "if (${condition:true}) {\n    $0\n}", "if block"),
            templates.Template("tab", "*", "a\tb\\c", "two\nlines\tand a tab"),
        ])
        self.assertEqual(
            "if\tif (${condition:true}) {\\n    $0\\n}\tif block\n"
            "tab\ta\\tb\\\\c\ttwo\\nlines\\tand a tab",
            templates.howl_rows(registry))

    def test_a_template_without_a_description_has_only_two_fields(self):
        registry = templates.TemplateRegistry([templates.Template("log", "php", "log($0)")])
        self.assertEqual("log\tlog($0)", templates.howl_rows(registry))

    def test_every_built_in_template_decodes_to_its_body_and_description(self):
        for template in templates.builtin_registry().templates:
            row = templates.howl_rows(templates.TemplateRegistry([template]))
            fields = row.split("\t")
            self.assertEqual(template.trigger, fields[0])
            self.assertEqual(template.body, templates.unescape(fields[1]))
            if template.description:
                self.assertEqual(3, len(fields), template.trigger)
                self.assertEqual(template.description, templates.unescape(fields[2]))
            else:
                self.assertEqual(2, len(fields), template.trigger)

    def test_escape_is_the_opposite_of_unescape(self):
        for text in ("plain", "a\tb", "line\nbreak", "back\\slash", "\\n is not a break", "mixed \\\t\n end"):
            self.assertEqual(text, templates.unescape(templates.escape(text)))

    def test_no_templates_give_no_rows(self):
        self.assertEqual("", templates.howl_rows(templates.TemplateRegistry([])))

    def test_a_template_with_variables_is_refused(self):
        registry = templates.TemplateRegistry([templates.Template("x", "php", "$0", "", None, {"a": "b"})])
        with self.assertRaises(ValueError):
            templates.howl_rows(registry)


if __name__ == "__main__":
    unittest.main()
