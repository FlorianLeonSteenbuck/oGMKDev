import unittest

from ogmkdev import theme


class ThemeTests(unittest.TestCase):
    def test_every_palette_defines_all_colors_used_by_tags(self):
        needed = set()
        for mode in theme.MODES:
            base = theme.BASE[mode]
            needed |= set(base)
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)
                self.assertEqual(set(colors), needed, (mode, scheme))
                for props in theme.tag_properties(colors).values():
                    for value in props.values():
                        if isinstance(value, str) and value.startswith("#"):
                            self.assertRegex(value, r"^#[0-9A-Fa-f]{6}$")

    def test_text_is_readable_in_every_mode_and_scheme(self):
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)
                background = colors["background"]
                for key in ("foreground", "keyword", "string", "number", "regexp", "operator",
                            "engine", "heading", "marker", "bullet", "ordered", "link", "code", "variable", "attribute",
                            "code_inline", "quote", "rule", "fence"):
                    ratio = theme.contrast_ratio(colors[key], background)
                    self.assertGreaterEqual(ratio, 4.5, f"{mode}/{scheme} {key}: {ratio:.2f}")
                ratio = theme.contrast_ratio(colors["comment"], background)
                self.assertGreaterEqual(ratio, 4.5, f"{mode}/{scheme} comment: {ratio:.2f}")
                self.assertGreaterEqual(theme.contrast_ratio(colors["foreground"], colors["gutter_background"]), 4.5)
                self.assertGreaterEqual(theme.contrast_ratio(colors["chrome_text"], colors["chrome"]), 4.5,
                                        f"{mode}/{scheme} chrome")

    def test_dark_mode_is_dark_and_light_mode_is_light(self):
        self.assertLess(theme.luminance(theme.palette("dark")["background"]), 0.05)
        self.assertGreater(theme.luminance(theme.palette("light")["background"]), 0.9)

    def test_blend_keeps_dark_grey_structure_with_purple_accent(self):
        blend = theme.palette("light", "blend")
        self.assertEqual(blend["keyword"], "#7A2EC0")
        self.assertEqual(blend["string"], theme.BASE["light"]["string"])
        eclipse = theme.palette("light", "eclipse")
        classic = theme.palette("light", "classic")
        self.assertEqual(eclipse["keyword"], "#7F0055")
        self.assertEqual(classic["keyword"], "#0033B3")
        self.assertNotEqual(blend["keyword"], classic["keyword"])

    def test_unknown_mode_or_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            theme.palette("sepia")
        with self.assertRaises(ValueError):
            theme.palette("light", "vim")

    def test_css_contains_the_text_and_gutter_colors(self):
        css = theme.css(theme.palette("dark"))
        self.assertIn("background-color: #2B2B2D", css)
        self.assertIn("textview border", css)
        self.assertIn("background-color: #3C3F41", css)


class BareDownStyleTests(unittest.TestCase):
    """The Howl theme of the frame colours the BareDown styles with their font properties."""

    def test_the_baredown_styles_carry_their_font_properties(self):
        from ogmkdev.frame.theme import howl_css
        rules = {line.split(" {")[0]: line for line in howl_css("light", "blend").splitlines()
                 if line.startswith("style.")}
        self.assertIn("font-weight: bold;", rules["style.heading"])
        self.assertIn("font-style: italic;", rules["style.quote"])
        self.assertIn("text-decoration: underline;", rules["style.link"])


class CursorFlairTests(unittest.TestCase):
    """The Howl theme of the frame draws the cursor and the extra carets in every shape of ogmkdev_cursor_style."""

    NAMES = ("cursor", "block_cursor", "underline_cursor",
             "inactive_cursor", "inactive_block_cursor", "inactive_underline_cursor")

    def test_the_theme_defines_every_shape_with_and_without_focus(self):
        from ogmkdev.frame.theme import howl_css
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                css = howl_css(mode, scheme)
                for name in self.NAMES:
                    self.assertRegex(css, rf"(?m)^flair\.{name} \{{.*shape: (pipe|rectangle|underline);.*\}}$",
                                     f"{mode}/{scheme} {name}")

    def test_the_cursor_is_seen_on_the_background_and_on_the_current_line(self):
        from ogmkdev.frame.theme import caret_colours
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)
                caret = caret_colours(colors)
                for background in ("background", "current_line"):
                    self.assertGreaterEqual(theme.contrast_ratio(caret["active"], colors[background]), 4.5,
                                            f"{mode}/{scheme} active on {background}")
                    self.assertGreaterEqual(theme.contrast_ratio(caret["inactive"], colors[background]), 3.0,
                                            f"{mode}/{scheme} dimmed on {background}")
                self.assertGreaterEqual(theme.contrast_ratio(caret["text"], caret["active"]), 4.5,
                                        f"{mode}/{scheme}: the letter under a block")

    def test_the_cursor_without_focus_is_dimmer_than_with_it(self):
        from ogmkdev.frame.theme import caret_colours
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)
                caret = caret_colours(colors)
                self.assertLess(theme.contrast_ratio(caret["inactive"], colors["background"]),
                                theme.contrast_ratio(caret["active"], colors["background"]), f"{mode}/{scheme}")


class VeilFlairTests(unittest.TestCase):
    """A flair is drawn over the text, so what marks text (the row that is selected in a list of the editor, a search hit) is a
    translucent veil of the accent colour: with an opaque colour the text it marks is gone."""

    NAMES = ("list-selection", "search")

    def test_the_marks_are_translucent_veils(self):
        from ogmkdev.frame.theme import VEIL_ALPHA, howl_css
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                accent = theme.palette(mode, scheme)["accent"]
                for name in self.NAMES:
                    self.assertRegex(howl_css(mode, scheme),
                                     rf"(?m)^flair\.{name} \{{ shape: rectangle; "
                                     rf"background-color: alpha\({accent}, {VEIL_ALPHA}\); \}}$", f"{mode}/{scheme} {name}")
        self.assertLess(VEIL_ALPHA, 0.35)

    def test_the_text_under_the_veil_is_still_read(self):
        from ogmkdev.frame.theme import VEIL_ALPHA, _mix
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)

                def veiled(colour):
                    return _mix(colour, colors["accent"], VEIL_ALPHA)

                self.assertGreaterEqual(theme.contrast_ratio(veiled(colors["foreground"]), veiled(colors["background"])),
                                        4.5, f"{mode}/{scheme}")


class PointerLinkFlairTests(unittest.TestCase):
    """What the mouse can follow is underlined with the link colour of the palette, in every mode and scheme."""

    def test_the_underline_has_the_link_colour_of_the_palette(self):
        from ogmkdev.frame.theme import howl_css
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                link = theme.palette(mode, scheme)["link"]
                self.assertRegex(howl_css(mode, scheme),
                                 rf"(?m)^flair\.pointer-link \{{ shape: underline; border-color: {link}; width: 1px; \}}$",
                                 f"{mode}/{scheme}")

    def test_the_link_colour_is_read_on_the_background(self):
        for mode in theme.MODES:
            for scheme in theme.SCHEMES:
                colors = theme.palette(mode, scheme)
                self.assertGreaterEqual(theme.contrast_ratio(colors["link"], colors["background"]), 3.0, f"{mode}/{scheme}")


if __name__ == "__main__":
    unittest.main()
