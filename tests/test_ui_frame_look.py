"""The look of the frame: flat, in the colours of the palette and in the font of the desktop.

No bevels and no heavy borders: a button, a tab or a menu entry has no frame until the pointer is on it, a hairline in the border
colour divides the parts, and the state of a widget is a tint of the text colour (hover) or of the accent (the selected entry of a
menu, the tab that is shown, a field that has the focus). The colours only come from the palette, so the same rules fit the light
and the dark mode, and the chrome of the frame has the font of the desktop, not the font of the editor.

The first tests read the CSS and need no GTK. The rest needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so;
they look at what GTK really draws.
"""

import os
import re
import unittest
from dataclasses import replace

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, walk, write

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # noqa: E402

    from ogmkdev.frame import theme as frame_theme  # noqa: E402
    from tests.test_ui_frame_icons import hex_rgb, near, pixels_of  # noqa: E402
except Exception:  # pragma: no cover - reported as a skip
    pass

from ogmkdev import langcolors  # noqa: E402
from ogmkdev import theme as palettes  # noqa: E402
from ogmkdev.settings import SETTINGS_BY_KEY  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# the card of a toast, and every rule of a toast: the one place of the CSS with a stripe of four pixels and with a font of its own
TOAST_CARD = re.compile(r"(?m)^\.ogmkdev-toast \{[^}]*\}")
TOAST_RULES = re.compile(r"(?m)^\.ogmkdev-toast[^{\n]*\{[^}]*\}")


def blend(top, bottom, alpha):
    """The colour of ``top`` (#RRGGBB) painted with ``alpha`` over ``bottom`` (#RRGGBB), as (red, green, blue)."""
    return tuple(round(b + (t - b) * alpha) for t, b in zip(hex_rgb(top), hex_rgb(bottom)))


class FlatCssTests(unittest.TestCase):
    def all_css(self):
        for mode in palettes.MODES:
            for scheme in palettes.SCHEMES:
                yield mode, scheme, palettes.palette(mode, scheme), frame_theme.frame_css(mode, scheme)

    def test_every_colour_of_the_css_is_a_colour_of_the_palette(self):
        for mode, scheme, colours, css in self.all_css():
            with self.subTest(mode=mode, scheme=scheme):
                allowed = {value.upper() for value in colours.values() if re.fullmatch(r"#[0-9A-Fa-f]{6}", value)}
                allowed |= {value.upper() for value in frame_theme.ROLE_COLOURS[mode].values()}  # the folder roles (toolbar tones)
                allowed.add(frame_theme.muted_colour(mode).upper())  # what the explorer does not show (the Ignored button)
                allowed.add("#000000")  # the shadow of a menu
                allowed |= {value.upper() for value in palettes.TOAST_COLORS.values()}  # the stripe of an error, a warning, a hint
                allowed |= {value.upper() for value in langcolors.COLORS.values()}  # the stripe of a language: one for every mode
                found = {value.upper() for value in re.findall(r"#[0-9A-Fa-f]{6}\b", css)}
                self.assertEqual(set(), found - allowed, "a colour that is not in the palette")

    def test_no_border_is_heavy(self):
        # the Windows 95 look is borders of three and more pixels with a bevel; the hairline is one, the strongest line is two
        # (the stripe at the left edge of a toast is the one exception: one side of a card, in the colour of its kind or language)
        for mode, scheme, _colours, css in self.all_css():
            card = TOAST_CARD.search(css)
            self.assertIsNotNone(card, (mode, scheme))
            self.assertIn("border-left-width: 4px;", card.group(0))
            self.assertIn("border: 1px solid", card.group(0), "the other three sides are a hairline")
            css = css.replace(card.group(0), "")
            widths = [int(width) for width in re.findall(r"border(?:-(?:top|right|bottom|left))?(?:-width)?:\s*(\d+)px", css)]
            self.assertTrue(widths)
            self.assertLessEqual(max(widths), 2, (mode, scheme))
            self.assertNotIn("outset", css)
            self.assertNotIn("linear-gradient(to top", css, "a gradient fill on a widget is a bevel")

    def test_the_corners_are_rounded_a_little_and_never_square(self):
        css = frame_theme.frame_css("light", "blend")
        for selector in ("button", "entry, searchentry", "spinbutton", "menubar > item", "popover.menu modelbutton"):
            match = re.search(r"(?m)^" + re.escape(selector) + r" \{[^}]*?border-radius: (\d+)px", css)
            self.assertIsNotNone(match, f"{selector} has no radius")
            self.assertTrue(2 <= int(match.group(1)) <= 8, f"{selector} has a radius of {match.group(1)}px")
        self.assertNotRegex(css, r"(?m)^(?:toolbar )?button[^{]*\{[^}]*border-radius: 0[;p ]")

    def test_the_states_are_tints_of_the_text_and_the_accent_of_the_palette(self):
        for mode, scheme, colours, css in self.all_css():
            text, accent = colours["foreground"], colours["accent"]
            self.assertIn(f"button:hover {{ background-color: alpha({text}, 0.09); }}", css, (mode, scheme))
            self.assertIn(f"button:active, button:checked {{ background-color: alpha({text}, 0.16); }}", css)
            self.assertIn(f"notebook > header.top tab:checked {{ box-shadow: inset 0 -2px {accent}; }}", css)
            self.assertIn(f"menubar > item:hover, menubar > item:checked {{ background-color: alpha({accent}, 0.20); }}", css)

    def test_a_switch_and_a_row_of_buttons_side_by_side_take_the_accent_of_the_palette(self):
        for mode, scheme, colours, css in self.all_css():
            accent, text = colours["accent"], colours["foreground"]
            with self.subTest(mode=mode, scheme=scheme):
                self.assertIn(f"switch:checked {{ background-color: {accent}; border-color: {accent}; }}", css)
                self.assertIn(f"switch slider {{ background-image: none; background-color: {colours['background']};", css)
                self.assertIn(f".ogmkdev-segmented button:checked {{ background-color: alpha({accent}, 0.30); "
                              f"border-color: {accent}; }}", css)
                self.assertIn(f".ogmkdev-segmented button:hover {{ background-color: alpha({text}, 0.09); }}", css)
        css = frame_theme.frame_css("light", "blend")
        # the buttons are one control: a hairline between two of them (they overlap by it), the ends rounded and the middle square
        self.assertIn(".ogmkdev-segmented button:not(:first-child) { margin-left: -1px; }", css)
        self.assertRegex(css, r"\.ogmkdev-segmented button \{[^}]*border-radius: 0;")
        self.assertIn(".ogmkdev-segmented button:first-child { border-top-left-radius: 4px; border-bottom-left-radius: 4px; }", css)
        self.assertIn(".ogmkdev-segmented button:last-child { border-top-right-radius: 4px; border-bottom-right-radius: 4px; }", css)

    def test_the_entry_of_a_menu_the_keyboard_is_on_has_the_tint_too(self):
        # GTK's own theme paints the ':selected' entry light grey with black text on every palette: ours must win over it
        css = frame_theme.frame_css("dark", "blend")
        rule = re.search(r"(popover\.menu modelbutton:hover[^{]*)\{([^}]*)\}", css)
        self.assertIsNotNone(rule)
        for state in ("hover", "focus", "selected"):
            self.assertIn(f"popover.menu modelbutton:{state}", rule.group(1))
        self.assertIn("alpha(", rule.group(2))

    def test_a_label_or_box_on_a_button_does_not_cover_its_tint(self):
        # the chrome rule paints every label and box; without this one the tint of a hovered button would be hidden under them
        css = frame_theme.frame_css("light", "blend")
        match = re.search(r"(?m)^(button label[^{]*)\{\s*background-color: transparent;\s*\}", css)
        self.assertIsNotNone(match)
        for node in ("button label", "button box", "modelbutton label", "menubar > item label", "notebook > header tab label"):
            self.assertIn(node, match.group(1))

    def test_the_chrome_has_no_font_of_its_own(self):
        # the font of the frame is the font of the desktop: neither our CSS nor the theme of Howl sets the family or size of windows
        # (a toast is a popover that hangs on the editor, so it would have the font of the editor: its rules say the font of the
        # desktop again, and its code is monospace; ``test_langcolors`` has them)
        for _mode, _scheme, _colours, css in self.all_css():
            chrome = TOAST_RULES.sub("", css)
            self.assertIn("font-family", css)
            self.assertNotIn("font-family", chrome)
            self.assertNotIn("font-size", chrome)
        for mode in palettes.MODES:
            self.assertNotIn("font-family", frame_theme.howl_css(mode, "blend"))

    def test_howl_sets_the_editor_font_on_its_own_widgets_and_popups_not_on_every_window(self):
        with open(os.path.join(ROOT, "howl", "lib", "howl", "ui", "theme.moon"), encoding="utf-8") as handle:
            source = handle.read()
        start = source.index("base_css = [[") + len("base_css = [[")
        base = re.sub(r"/\*.*?\*/", "", source[start:source.index("]]", start)], flags=re.S)  # (without the comments)
        base = re.sub(r"\$\{\w+\}", "0", base)  # (and without the ${font} of the template: it has braces too)
        rules = [(selector.strip(), body) for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", base)]
        with_font = [selector for selector, body in rules if "font-family" in body]
        self.assertIn(".content-box", with_font)
        self.assertIn("popover:not(.menu)", with_font)
        for selector in with_font:
            self.assertNotRegex(selector, r"^(window|dialog|\*)$", f"{selector} gives the whole frame the font of the editor")
            self.assertNotEqual("popover", selector, "a bare popover rule also hits the menus of the frame")
        self.assertEqual([], [selector for selector, _body in rules if re.search(r"popover\s+arrow$", selector)],
                         "'popover arrow' also matches the arrow of every submenu")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class FlatLookTests(FrameTestCase):
    def labels_of(self, widget):
        return [item for item in walk(widget) if isinstance(item, Gtk.Label) and item.get_label()]

    def family_of(self, widget):
        return widget.get_pango_context().get_font_description().get_family() or ""

    def test_the_chrome_has_the_font_of_the_desktop_and_the_editor_widgets_the_font_of_the_editor(self):
        frame = self.frame([write(self.folder, "a.txt", "x\n")])
        pump_until(lambda: False, timeout=0.5)
        content = [item for item in walk(frame) if "content-box" in item.get_css_classes()]
        self.assertTrue(content, "the editor has no content box")
        editor_labels = {label for box in content for label in self.labels_of(box)}
        self.assertTrue(editor_labels, "the footer of the editor shows nothing")
        chrome = [label for label in self.labels_of(frame) if label not in editor_labels]
        self.assertGreater(len(chrome), 10)
        for label in chrome:
            self.assertNotIn("monospace", self.family_of(label).lower(), f"'{label.get_label()}' is in the font of the editor")
        for label in editor_labels:
            self.assertIn("monospace", self.family_of(label).lower(), f"'{label.get_label()}' is not in the editor font")

    def test_a_flat_button_has_no_frame_and_no_fill_until_the_pointer_is_on_it_and_then_a_tint_of_the_text(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame(mode=mode)
                pump_until(lambda: False, timeout=0.4)
                button = next(item for item in walk(frame) if isinstance(item, Gtk.Button) and item.get_icon_name() == "edit-undo-symbolic")
                width, height, at = pixels_of(button)
                self.assertEqual(0, at(4, 4)[3], "a flat button is painted before the pointer is on it")
                self.assertEqual(0, at(0, height // 2)[3], "a flat button has a border")
                button.set_state_flags(Gtk.StateFlags.PRELIGHT, False)
                pump_until(lambda: False, timeout=0.8)  # (GTK fades a button to its hover colour in 200 ms)
                _width, _height, hovered = pixels_of(button)
                tint = hovered(4, 4)
                text = palettes.palette(mode, "blend")["foreground"]
                self.assertTrue(near(tint, hex_rgb(text), 14), f"the hover is not in the colour of the text: {tint}")
                self.assertTrue(20 <= tint[3] <= 26, f"the hover is not a tint of 9 percent: alpha {tint[3]}")
                self.assertAlmostEqual(tint[3], hovered(0, height // 2)[3], delta=2, msg="the hovered button has a border line")
                button.unset_state_flags(Gtk.StateFlags.PRELIGHT)

    def test_the_tab_that_is_shown_has_a_line_of_the_accent_at_its_inner_edge(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame([write(self.folder, f"{mode}.txt", "x\n")], mode=mode)
                pump_until(lambda: False, timeout=0.5)
                accent = hex_rgb(palettes.palette(mode, "blend")["accent"])
                tabs = [item for item in walk(frame) if item.get_css_name() == "tab" and item.get_mapped()
                        and item.get_state_flags() & Gtk.StateFlags.CHECKED and item.get_width() > 20]
                self.assertTrue(tabs, "no tab is shown as checked")
                checked = 0
                for tab in tabs:
                    notebook = tab
                    while notebook is not None and not isinstance(notebook, Gtk.Notebook):
                        notebook = notebook.get_parent()
                    width, height, at = pixels_of(tab)
                    along = {Gtk.PositionType.TOP: [(width // 2, height - n) for n in (1, 2)],
                             Gtk.PositionType.BOTTOM: [(width // 2, n - 1) for n in (1, 2)],
                             Gtk.PositionType.LEFT: [(width - n, height // 2) for n in (1, 2)],
                             Gtk.PositionType.RIGHT: [(n - 1, height // 2) for n in (1, 2)]}[notebook.get_tab_pos()]
                    self.assertTrue(any(near(at(*point), accent, 10) for point in along),
                                    f"the inner edge of the shown tab is {[at(*point) for point in along]}, not the accent {accent}")
                    checked += 1
                self.assertTrue(checked)

    def test_the_selected_entry_of_a_menu_is_a_tint_of_the_accent_not_the_light_grey_of_gtk(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame([write(self.folder, f"{mode}.txt", "x\n")], mode=mode)
                pump_until(lambda: False, timeout=0.5)
                colours = palettes.palette(mode, "blend")
                popup = next(item for item in walk(frame) if isinstance(item, Gtk.Popover)
                             and any(isinstance(label, Gtk.Label) and label.get_label() == "Multiple Cursors" for label in walk(item)))
                popup.popup()
                self.assertTrue(pump_until(lambda: popup.get_mapped(), timeout=5))
                entries = [item for item in walk(popup) if item.get_css_name() == "modelbutton" and item.get_mapped()]
                self.assertGreater(len(entries), 3)
                entry = entries[3]
                wanted = blend(colours["accent"], colours["chrome"], 0.20)
                for flag in (Gtk.StateFlags.SELECTED, Gtk.StateFlags.PRELIGHT, Gtk.StateFlags.FOCUSED):
                    entry.set_state_flags(flag, False)
                    pump_until(lambda: False, timeout=0.2)
                    width, height, at = pixels_of(entry)
                    pixel = at(3, height // 2)
                    # (the entry itself is transparent where its tint is: the colour is what the tint makes of the menu under it)
                    flat = tuple(round(c * pixel[3] / 255 + b * (255 - pixel[3]) / 255) for c, b in zip(pixel[:3], hex_rgb(colours["chrome"])))
                    self.assertTrue(near(flat, wanted, 8), f"{flag}: the entry is {flat}, not the tint {wanted}")
                    self.assertFalse(near(flat, (232, 230, 227), 3), f"{flag}: the entry has the light grey of GTK's theme")
                    entry.unset_state_flags(flag)
                popup.popdown()

    def test_a_spin_button_a_switch_and_a_check_mark_follow_the_palette(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame(mode=mode)
                pump_until(lambda: False, timeout=0.4)
                colours = palettes.palette(mode, "blend")
                dialog = frame._settings_window("Editor / Indentation")
                self.addCleanup(dialog.destroy)
                pump_until(lambda: False, timeout=0.6)
                spins = [item for item in walk(dialog) if isinstance(item, Gtk.SpinButton) and item.get_mapped()]
                self.assertTrue(spins, "no spin button on the page")
                width, height, at = pixels_of(spins[0])
                self.assertTrue(near(at(4, height // 2), hex_rgb(colours["background"]), 6), f"the field of the spin button is {at(4, height // 2)}")
                self.assertEqual(hex_rgb(colours["chrome_border"]), tuple(at(0, height // 2)[:3]), "the spin button has no hairline")
                # the page "Editor / Files" has switches; the pill of one that is on is in the accent, the one that is off is not
                dialog.select_category("Editor / Files")
                pump_until(lambda: False, timeout=0.6)
                switches = [item for item in walk(dialog) if isinstance(item, Gtk.Switch) and item.get_mapped()]
                on = [item for item in switches if item.get_active()]
                off = [item for item in switches if not item.get_active()]
                self.assertTrue(on and off, "the page has a switch that is on and one that is off")
                width, height, at = pixels_of(on[0])
                self.assertTrue(near(at(width // 4, height // 2), hex_rgb(colours["accent"]), 8),
                                f"the pill of a switch that is on is {at(width // 4, height // 2)}")
                width, height, at = pixels_of(off[0])
                self.assertFalse(near(at(width * 3 // 4, height // 2), hex_rgb(colours["accent"]), 40),
                                 f"the pill of a switch that is off is {at(width * 3 // 4, height // 2)}")
                # a setting that names the check box is shown with one; a check box that is on is in the accent
                dialog.page.append(dialog._row_for(replace(SETTINGS_BY_KEY["insert_final_newline"], ui="check")))
                pump_until(lambda: False, timeout=0.6)
                marks = [item for item in walk(dialog) if item.get_css_name() == "check" and item.get_mapped()
                         and item.get_state_flags() & Gtk.StateFlags.CHECKED]
                self.assertTrue(marks, "no check box is on")
                width, height, at = pixels_of(marks[0])
                self.assertTrue(near(at(2, 2), hex_rgb(colours["accent"]), 8), f"a check box that is on is {at(2, 2)}")


if __name__ == "__main__":
    unittest.main()
