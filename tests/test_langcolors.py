"""One colour for every language (``ogmkdev/langcolors.py``): the stripe on the tab of a file and the stripe of the documentation of a
declaration, and the style rules that give the colours to the widgets."""

import math
import unittest

from ogmkdev import langcolors, langpages, languages, theme
from ogmkdev.frame import theme as frame_theme


def lab(colour):
    """The colour in CIE Lab (D65), in which the distance of two colours is how different they look."""
    red, green, blue = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]

    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = linear(red), linear(green), linear(blue)
    x = (0.4124 * red + 0.3576 * green + 0.1805 * blue) / 0.95047
    y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    z = (0.0193 * red + 0.1192 * green + 0.9505 * blue) / 1.08883

    def cube(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    return 116 * cube(y) - 16, 500 * (cube(x) - cube(y)), 200 * (cube(y) - cube(z))


class TableTests(unittest.TestCase):
    def test_every_language_of_the_settings_has_a_colour_but_plain_text(self):
        for page in langpages.PAGES:
            if page.key == langcolors.TEXT:
                self.assertEqual("", langcolors.color_of(page.key), "plain text has no stripe")
            else:
                self.assertIn(page.key, langcolors.COLORS, f"the page of {page.name} has no colour")

    def test_every_language_of_the_registry_has_a_colour_but_plain_text(self):
        for key in languages.LANGUAGES:
            if key != langcolors.TEXT:
                self.assertIn(key, langcolors.COLORS, f"{key} has no colour")

    def test_there_is_no_colour_for_what_is_no_language(self):
        known = {page.key for page in langpages.PAGES} | set(languages.LANGUAGES)
        self.assertEqual([], sorted(set(langcolors.COLORS) - known))

    def test_a_colour_is_six_hex_digits(self):
        for key, colour in langcolors.COLORS.items():
            self.assertRegex(colour, r"^#[0-9A-F]{6}$", key)

    def test_no_two_languages_look_alike(self):
        keys = list(langcolors.COLORS)
        near = []
        for number, first in enumerate(keys):
            for second in keys[number + 1:]:
                distance = math.dist(lab(langcolors.COLORS[first]), lab(langcolors.COLORS[second]))
                if distance < 10:
                    near.append((round(distance, 1), first, second))
        self.assertEqual([], near)

    def test_the_languages_that_stand_next_to_each_other_most_often_are_clearly_apart(self):
        common = ("php", "python", "ecmascript", "html", "css", "sql", "json", "markdown", "xml", "typescript", "yaml", "jsx", "tsx")
        for number, first in enumerate(common):
            for second in common[number + 1:]:
                distance = math.dist(lab(langcolors.COLORS[first]), lab(langcolors.COLORS[second]))
                self.assertGreaterEqual(distance, 15, f"{first} and {second}")

    def test_a_colour_stands_out_on_the_chrome_of_every_mode_and_scheme(self):
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                chrome = theme.palette(mode, scheme)["chrome"]
                for key, colour in langcolors.COLORS.items():
                    self.assertGreaterEqual(theme.contrast_ratio(colour, chrome), 1.4, f"{key} on {mode}/{scheme}")


class KeyTests(unittest.TestCase):
    def test_the_language_of_a_file_is_the_one_that_is_detected(self):
        for name, key in (("a.php", "php"), ("a.py", "python"), ("a.tsx", "tsx"), ("a.ts", "typescript"), ("a.js", "ecmascript"),
                          ("a.jsx", "jsx"), ("a.css", "css"), ("a.scss", "scss"), ("a.html", "html"), ("a.json", "json"),
                          ("a.md", "markdown"), ("a.svg", "svg"), ("a.xsl", "xslt"), ("a.vue", "vue"), ("q.sql", "sql")):
            self.assertEqual(key, langcolors.key_of(f"/p/{name}"), name)

    def test_a_dialect_of_sql_that_the_name_of_the_file_gives_is_a_language_of_its_own(self):
        self.assertEqual("sql_mysql", langcolors.key_of("/p/schema.mysql.sql"))
        self.assertEqual("sql_mssql", langcolors.key_of("/p/schema.mssql.sql"))
        self.assertEqual("sql_apache_hive", langcolors.key_of("/p/jobs.apache-hive.sql"))
        self.assertEqual("sql", langcolors.key_of("/p/schema.sql"))

    def test_a_dialect_that_editorconfig_sets_counts_too(self):
        self.assertEqual("sql_postgresql", langcolors.key_of("/p/q.sql", {"ogmkdev_language": "postgres"}))
        self.assertEqual("python", langcolors.key_of("/p/script", {"ogmkdev_language": "python"}))

    def test_a_template_layer_is_the_language_of_its_file(self):
        self.assertEqual("mustache", langcolors.key_of("/p/page.mustache.html"))
        self.assertEqual("twig", langcolors.key_of("/p/page.twig.html"))

    def test_a_language_that_has_a_page_but_no_lexer_is_found_by_the_extension_of_the_page(self):
        for name, key in (("main.go", "go"), ("lib.rs", "rust"), ("a.zig", "zig"), ("a.rb", "ruby"), ("a.lua", "lua"),
                          ("a.yml", "yaml"), ("a.yaml", "yaml"), ("main.tf", "terraform"), ("a.feature", "gherkin"),
                          ("a.dart", "dart"), ("a.coffee", "coffeescript"), ("a.j2", "jinja2")):
            self.assertEqual(key, langcolors.key_of(f"/p/{name}"), name)

    def test_what_is_no_language_is_text(self):
        for name in ("notes.txt", "Makefile", "file.unknownextension", ".hidden", "archive.tar.gz"):
            self.assertEqual("text", langcolors.key_of(f"/p/{name}"), name)

    def test_the_colour_of_a_file_is_the_colour_of_its_language(self):
        self.assertEqual(langcolors.COLORS["php"], langcolors.color_for("/p/a.php"))
        self.assertEqual(langcolors.COLORS["sql_mysql"], langcolors.color_for("/p/a.mysql.sql"))
        self.assertEqual("", langcolors.color_for("/p/notes.txt"))
        self.assertEqual("", langcolors.color_of("nonsense"))

    def test_the_style_class_names_the_language(self):
        self.assertEqual("ogmkdev-lang-php", langcolors.css_class("php"))
        self.assertEqual("ogmkdev-lang-sql_mysql", langcolors.css_class("sql_mysql"))


class RuleTests(unittest.TestCase):
    def rules(self):
        return theme.language_css()

    def test_every_language_has_a_stripe_for_its_toast_and_for_its_tab_thin_and_thick(self):
        text = "\n".join(self.rules())
        for key, colour in langcolors.COLORS.items():
            name = langcolors.css_class(key)
            self.assertIn(f".ogmkdev-toast.{name} {{ border-left-color: {colour}; }}", text)
            self.assertIn(f"notebook > header tab .ogmkdev-tab.{name} {{ box-shadow: inset 0 2px alpha({colour}, 0.55); }}", text)
            self.assertIn(f"notebook > header tab:checked .ogmkdev-tab.{name} {{ box-shadow: inset 0 3px {colour}; }}", text)

    def test_the_tab_of_a_file_fills_the_tab_of_the_notebook_and_lets_its_lines_through(self):
        text = "\n".join(self.rules())
        self.assertIn("notebook.ogmkdev-editor-pane > header.top tab { padding: 0; }", text)
        self.assertRegex(text, r"\.ogmkdev-tab \{[^}]*background-color: transparent;")

    def test_the_palette_has_them_in_every_mode(self):
        for mode in theme.MODES:
            css = theme.css(theme.palette(mode))
            self.assertIn(".ogmkdev-toast.ogmkdev-lang-php", css)
            self.assertIn("ogmkdev-tab.ogmkdev-lang-python", css)

    def test_a_rule_of_a_language_beats_the_stripe_of_the_kind_of_a_toast(self):
        css = theme.css(theme.palette("light"))
        self.assertLess(css.index(".ogmkdev-toast-doc"), css.index(".ogmkdev-toast.ogmkdev-lang-php"),
                        "later, and with a class more: it wins")

    def test_the_links_of_a_toast_are_in_the_accent(self):
        colors = theme.palette("light")
        css = theme.css(colors)
        self.assertIn(f".ogmkdev-toast-body link, .ogmkdev-toast-body link:link, .ogmkdev-toast-body link:visited {{ color: "
                      f"{colors['accent']}; }}", css)


class FontTests(unittest.TestCase):
    def test_a_toast_has_the_font_of_the_desktop_and_not_the_one_of_the_editor_it_hangs_on(self):
        self.assertEqual('.ogmkdev-toast { font-family: "Cantarell"; font-size: 11pt; }', frame_theme.ui_font_rule("Cantarell", 11.0))
        self.assertEqual('.ogmkdev-toast { font-family: "Noto Sans"; font-size: 10.5pt; }', frame_theme.ui_font_rule("Noto Sans", 10.5))
        self.assertEqual('.ogmkdev-toast { font-family: "Sans"; }', frame_theme.ui_font_rule("Sans", 0.0))

    def test_without_a_font_of_the_desktop_it_goes_back_to_the_default_of_gtk(self):
        self.assertEqual(".ogmkdev-toast { font-family: initial; font-size: initial; }", frame_theme.ui_font_rule())

    def test_the_css_of_the_frame_has_the_rule_and_takes_the_font_it_is_given(self):
        self.assertIn(".ogmkdev-toast { font-family: initial; font-size: initial; }", frame_theme.frame_css("light", "blend"))
        css = frame_theme.frame_css("dark", "blend", ("Cantarell", 11.0))
        self.assertIn('.ogmkdev-toast { font-family: "Cantarell"; font-size: 11pt; }', css)
        self.assertNotIn("font-family: initial", css)

    def test_the_code_in_a_toast_has_a_font_of_its_own(self):
        """Its rule is on the label of the code, which no font of the card can reach: what a node has itself is not inherited."""
        css = frame_theme.frame_css("light", "blend", ("Cantarell", 11.0))
        self.assertRegex(css, r"\.ogmkdev-toast-code \{ font-family: monospace; \}")
        self.assertRegex(css, r"\.ogmkdev-toast-doc \.ogmkdev-toast-title \{ font-family: monospace; \}")


if __name__ == "__main__":
    unittest.main()
