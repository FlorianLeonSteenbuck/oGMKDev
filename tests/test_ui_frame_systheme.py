"""The look of the frame does not depend on the theme of the system.

The frame paints its menus, bars and popups from its own palette. A theme of the system (a dark one under the light mode of the
frame, or one that draws the menu bar with an image, the popups with a frame and the controls of a window as coloured dots) must not
show through: the menu bar was a dark pill in the light mode, the popups had a square of the chrome colour and a dark frame around
their rounded corners, and the window controls of the About dialog were an empty box.

Needs PyGObject with GTK 4, a display and libhowl.so.
"""

import os
import shutil
import tempfile
import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, text_area_of, walk, window_pixels, write

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk  # noqa: E402

    from ogmkdev.frame import icons  # noqa: E402
    from tests.test_ui_frame_icons import hex_rgb, near, pixels_of  # noqa: E402
except Exception:  # pragma: no cover - reported as a skip
    pass

from ogmkdev import theme as palettes  # noqa: E402

# A theme that paints what the frame paints itself: an image on the menu bar and on its entries, a frame, a ring and a heavy shadow on
# the popups, dots as the controls of a window with the glyph shown under the pointer only.
HOSTILE_THEME = """
menubar { background-image: linear-gradient(to bottom, #2b2b2b, #1a1a1a); border-radius: 0 0 8px 8px;
          box-shadow: 0 1px 3px rgba(0,0,0,.7); border: 1px solid #000; }
menubar > item { color: #dddddd; background-image: linear-gradient(#333, #222); }
popover { background-color: #2b2b2b; border: 2px solid #000; box-shadow: 0 0 0 3px #000; }
popover > contents { background-image: linear-gradient(#2b2b2b, #1a1a1a); border: 2px solid #000;
                     box-shadow: 0 0 0 2px #000, 0 6px 24px rgba(0,0,0,.9); border-radius: 12px; }
popover modelbutton { background-image: linear-gradient(#333, #222); color: #ddd; }
headerbar { background-image: linear-gradient(#222, #111); border-radius: 12px 12px 0 0; }
windowcontrols button { border-radius: 50%; background-color: #f38ba8; min-width: 14px; min-height: 14px; padding: 0; }
windowcontrols button image { opacity: 0; }
separator { background-color: #000; }
notebook.frame { border: 2px solid #000; }
"""


def chrome_rgb(mode):
    return hex_rgb(palettes.palette(mode, "blend")["chrome"])


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SystemThemeTests(FrameTestCase):
    def hostile(self):
        """Loads the hostile theme as the theme of the system is loaded (the priority of a theme) until the test ends."""
        provider = Gtk.CssProvider()
        provider.load_from_string(HOSTILE_THEME)
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_THEME)
        self.addCleanup(Gtk.StyleContext.remove_provider_for_display, display, provider)

    def popup_of(self, frame, item):
        """The popover of the menu bar that holds the entry ``item``, shown."""
        popup = next(widget for widget in walk(frame) if isinstance(widget, Gtk.Popover)
                     and any(isinstance(label, Gtk.Label) and label.get_label() == item for label in walk(widget)))
        popup.popup()
        self.assertTrue(pump_until(lambda: popup.get_mapped(), timeout=5))
        pump_until(lambda: False, timeout=0.4)
        self.addCleanup(self.shut, popup)
        return popup

    @staticmethod
    def shut(popup):
        """Lets a popup go down before its window is closed (GTK looks for the pointer on the surface of a popup that is gone)."""
        popup.popdown()
        pump_until(lambda: not popup.get_mapped(), timeout=3)
        pump_until(lambda: False, timeout=0.3)

    def test_a_theme_that_draws_the_menu_bar_with_an_image_does_not_make_it_a_dark_pill(self):
        self.hostile()
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame(mode=mode)
                pump_until(lambda: False, timeout=0.5)
                bar = next(widget for widget in walk(frame) if widget.get_css_name() == "menubar")
                found, bounds = bar.compute_bounds(frame)
                self.assertTrue(found)
                pixels = window_pixels(frame)
                # between the entries, at their ends and below the last one, in the middle of the bar's height
                y = int(bounds.get_y() + bounds.get_height() / 2)
                for x in (2, int(bounds.get_x() + bounds.get_width()) - 3, int(bounds.get_x() + bounds.get_width() / 2),
                          frame.get_width() - 20):
                    if 0 <= x < frame.get_width():
                        self.assertTrue(near(pixels[x, y], chrome_rgb(mode), 6), f"the menu bar at x={x} is {pixels[x, y]}")
                # the bottom corners are square: no rounded dark corner under the bar
                bottom = int(bounds.get_y() + bounds.get_height()) - 1
                self.assertTrue(near(pixels[2, bottom], chrome_rgb(mode), 6), f"the corner of the bar is {pixels[2, bottom]}")
                frame.close()

    def test_the_surface_of_a_popup_is_clear_around_the_rounded_corners(self):
        for hostile in (False, True):
            if hostile:
                self.hostile()
            for mode in ("light", "dark"):
                with self.subTest(hostile=hostile, mode=mode):
                    frame = self.frame(mode=mode)
                    pump_until(lambda: False, timeout=0.4)
                    popup = self.popup_of(frame, "Multiple Cursors")
                    width, height, at = pixels_of(popup)
                    for corner in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
                        self.assertEqual(0, at(*corner)[3], f"the corner {corner} of the surface of the popup is not clear: {at(*corner)}")
                    self.shut(popup)
                    frame.close()

    def test_a_popup_has_a_hairline_and_a_light_shadow_not_a_dark_frame(self):
        for hostile in (False, True):
            if hostile:
                self.hostile()
            for mode in ("light", "dark"):
                with self.subTest(hostile=hostile, mode=mode):
                    frame = self.frame(mode=mode)
                    pump_until(lambda: False, timeout=0.4)
                    colours = palettes.palette(mode, "blend")
                    popup = self.popup_of(frame, "Multiple Cursors")
                    width, height, at = pixels_of(popup)
                    middle = height // 2
                    # walk in from the left edge of the surface: clear, the shadow, the hairline, then the menu
                    row = [at(x, middle) for x in range(0, width // 2)]
                    line = next((index for index, pixel in enumerate(row) if near(pixel, hex_rgb(colours["chrome_border"]), 4)
                                 and pixel[3] == 255), None)
                    self.assertIsNotNone(line, "the popup has no hairline in the colour of the border")
                    self.assertLessEqual(max(pixel[3] for pixel in row[:line]), 60, "the shadow of the popup is dark")
                    self.assertTrue(near(row[line + 1], hex_rgb(colours["chrome"]), 6), "the menu is not in the colour of the chrome")
                    self.shut(popup)
                    frame.close()

    def test_the_controls_of_a_window_show_their_glyph_whatever_the_theme_does_with_them(self):
        self.hostile()
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame(mode=mode)
                pump_until(lambda: False, timeout=0.4)
                colours = palettes.palette(mode, "blend")
                frame.show_about()
                pump_until(lambda: False, timeout=0.8)
                about = next(window for window in Gtk.Window.list_toplevels() if isinstance(window, Gtk.AboutDialog))
                close = next(widget for widget in walk(about) if isinstance(widget, Gtk.Button) and "close" in widget.get_css_classes())
                image = close.get_first_child()
                width, height, at = pixels_of(image)
                text = hex_rgb(colours["chrome_text"])
                strokes = sum(1 for y in range(height) for x in range(width) if near(at(x, y), text, 40) and at(x, y)[3] > 200)
                self.assertGreater(strokes, 8, "the cross of the close button is not drawn")
                # the button is no coloured dot of the theme: its middle is the chrome of the bar, its corner clear or the bar
                button_width, button_height, button_at = pixels_of(close)
                self.assertFalse(near(button_at(2, button_height // 2), hex_rgb("#f38ba8"), 20), "the button is the dot of the theme")
                about.close()
                frame.close()


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class AboutLogoTests(FrameTestCase):
    """The logo of the About dialog is the logo of the program, from the icon theme when the program is installed and from
    packaging/logo.svg when it runs from a checkout (GTK drew its picture for a missing icon there)."""

    LOGO_PURPLE = (0x6D, 0x28, 0xD9)

    def about(self, frame):
        frame.show_about()
        pump_until(lambda: False, timeout=0.8)
        return next(window for window in Gtk.Window.list_toplevels() if isinstance(window, Gtk.AboutDialog))

    def test_a_program_that_runs_from_a_checkout_shows_the_logo_file(self):
        self.assertFalse(Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).has_icon(icons.APP_ICON), "the checkout has no installed icon")
        frame = self.frame()
        pump_until(lambda: False, timeout=0.4)
        about = self.about(frame)
        self.assertIsNotNone(about.get_logo(), "the logo is a picture made of the logo file")
        image = next(widget for widget in walk(about) if isinstance(widget, Gtk.Image) and widget.get_width() > 128)
        width, height, at = pixels_of(image)
        top_middle = at(width // 2, 6)
        self.assertTrue(near(top_middle, self.LOGO_PURPLE, 12), f"the top of the logo is {top_middle}, not the purple of the logo")
        self.assertEqual(0, at(4, height // 2)[3], "the logo is a square in the middle of the row, not a picture over the whole width")
        about.close()

    def test_an_installed_program_shows_the_logo_of_its_icon_theme(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "hicolor", "scalable", "apps"))
        shutil.copy(icons.LOGO_FILE, os.path.join(folder, "hicolor", "scalable", "apps", icons.APP_ICON + ".svg"))
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        before = theme.get_search_path()
        self.addCleanup(theme.set_search_path, before)
        theme.add_search_path(folder)
        self.assertEqual(("name", icons.APP_ICON), icons.logo_for(Gdk.Display.get_default()))
        frame = self.frame()
        pump_until(lambda: False, timeout=0.4)
        about = self.about(frame)
        self.assertEqual(icons.APP_ICON, about.get_logo_icon_name())
        about.close()


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DarkSystemThemeTests(FrameTestCase):
    """The same frame under the light and under the dark variant of the theme of the system looks the same."""

    def look(self, frame):
        pump_until(lambda: False, timeout=1.0)
        return window_pixels(frame)

    def test_the_frame_in_light_and_in_dark_mode_does_not_follow_the_dark_theme_of_the_system(self):
        settings = Gtk.Settings.get_default()
        self.addCleanup(settings.set_property, "gtk-application-prefer-dark-theme", False)
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                path = write(self.folder, f"{mode}.txt", "hello\n")
                frame = self.frame([path], mode=mode)
                settings.set_property("gtk-application-prefer-dark-theme", False)
                under_light = self.look(frame)
                settings.set_property("gtk-application-prefer-dark-theme", True)
                under_dark = self.look(frame)
                settings.set_property("gtk-application-prefer-dark-theme", False)
                area = text_area_of(frame, path)  # the editor draws its own text and a blinking caret: not the chrome
                found, bounds = area.compute_bounds(frame)
                self.assertTrue(found)
                left, top = int(bounds.get_x()), int(bounds.get_y())
                right, bottom = left + int(bounds.get_width()), top + int(bounds.get_height())
                differing = [(x, y) for y in range(under_light.height) for x in range(under_light.width)
                             if under_light[x, y] != under_dark[x, y] and not (left <= x < right and top <= y < bottom)]
                self.assertEqual([], differing[:20], f"{len(differing)} pixels of the chrome follow the theme of the system")
                frame.close()

    def test_a_dialog_in_light_mode_does_not_follow_the_dark_theme_of_the_system(self):
        settings = Gtk.Settings.get_default()
        self.addCleanup(settings.set_property, "gtk-application-prefer-dark-theme", False)
        frame = self.frame(mode="light")
        dialog = frame._settings_window("Editor / Indentation")
        self.addCleanup(dialog.destroy)
        pump_until(lambda: False, timeout=0.8)
        settings.set_property("gtk-application-prefer-dark-theme", False)
        pump_until(lambda: False, timeout=0.8)
        under_light = window_pixels(dialog)
        settings.set_property("gtk-application-prefer-dark-theme", True)
        pump_until(lambda: False, timeout=0.8)
        under_dark = window_pixels(dialog)
        # (the caret of a field blinks: the text of the fields is not compared)
        fields = []
        for widget in walk(dialog):
            if widget.get_css_name() == "text":
                found, bounds = widget.compute_bounds(dialog)
                if found:
                    fields.append((bounds.get_x(), bounds.get_y(), bounds.get_x() + bounds.get_width(), bounds.get_y() + bounds.get_height()))
        differing = [(x, y) for y in range(under_light.height) for x in range(under_light.width)
                     if under_light[x, y] != under_dark[x, y]
                     and not any(left <= x < right and top <= y < bottom for left, top, right, bottom in fields)]
        self.assertEqual([], differing[:20], f"{len(differing)} pixels of the settings dialog follow the theme of the system")


if __name__ == "__main__":
    unittest.main()
