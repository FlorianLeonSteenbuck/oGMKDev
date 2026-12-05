"""The icons of the frame: they come from the theme of our own (ogmkdev/icons/ogmkdev), not from the system, they follow the
light and the dark palette, the toolbar colours them by role, and the arrows of the menus are in the colour of the text.

The first tests read the files of the theme and the source of the frame and need no GTK. The rest needs PyGObject with GTK 4, a
display (run under xvfb-run) and libhowl.so; they look at what GTK really draws.
"""

import importlib.util
import os
import re
import unittest
import xml.etree.ElementTree as ElementTree

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, walk, write

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GdkPixbuf, Gtk  # noqa: E402

    from ogmkdev.frame import icons, theme as frame_theme  # noqa: E402
    from ogmkdev.frame.window import TOOLBAR  # noqa: E402
    from ogmkdev.theme import palette  # noqa: E402
except Exception:  # pragma: no cover - reported as a skip
    pass

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
THEME = os.path.join(ROOT, "ogmkdev", "icons", "ogmkdev")
SVG = "{http://www.w3.org/2000/svg}"


def theme_files():
    """(context, file name) of every icon file of the theme."""
    found = []
    for context in sorted(os.listdir(os.path.join(THEME, "scalable"))):
        for name in sorted(os.listdir(os.path.join(THEME, "scalable", context))):
            found.append((context, name))
    return found


def names_in_the_frame_code():
    """The icon names the code of the frame writes as string literals: new_from_icon_name("..."), icon_name="..." and the like."""
    found = set()
    folder = os.path.join(ROOT, "ogmkdev", "frame")
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                source = handle.read()
            found.update(re.findall(r'(?:new_from_icon_name|set_icon_name|icon_name=)\(?\s*"([a-z0-9-]+)"', source))
    found.discard("ogmkdev")  # the logo, installed with the package (packaging/logo.svg)
    return found


class ThemeFileTests(unittest.TestCase):
    def test_every_icon_is_a_symbolic_svg_that_gtk_can_paint_in_any_colour(self):
        # GTK sets the fill of path, rect and circle elements and nothing else: no strokes, no other shapes, no own colours in styles
        for context, name in theme_files():
            with self.subTest(icon=name):
                self.assertRegex(name, r"^[a-z0-9-]+-symbolic(-rtl)?\.svg$")
                root = ElementTree.parse(os.path.join(THEME, "scalable", context, name)).getroot()
                self.assertEqual(SVG + "svg", root.tag)
                self.assertEqual("0 0 16 16", root.get("viewBox"))
                shapes = list(root)
                self.assertTrue(shapes, "an icon without a shape")
                for shape in shapes:
                    self.assertIn(shape.tag, (SVG + "path", SVG + "rect", SVG + "circle"), "GTK does not colour this element")
                    self.assertIsNone(shape.get("stroke"), "GTK does not colour a stroke: draw the line as a shape")
                    self.assertIsNone(shape.get("style"))

    def test_the_index_of_the_theme_lists_the_folders_the_icons_are_in(self):
        with open(os.path.join(THEME, "index.theme"), encoding="utf-8") as handle:
            text = handle.read()
        directories = re.search(r"^Directories=(.*)$", text, re.M).group(1).split(",")
        for context, _name in theme_files():
            self.assertIn(f"scalable/{context}", directories)
        for directory in directories:
            self.assertTrue(os.path.isdir(os.path.join(THEME, directory)), directory)
            self.assertIn(f"[{directory}]", text)
        self.assertIn("Type=Scalable", text)

    def test_the_theme_has_every_icon_name_the_frame_and_gtk_widgets_ask_for(self):
        needed = set(names_in_the_frame_code()) | set(icons.GTK_NAMES)
        needed |= {item.icon for item in TOOLBAR if item not in (None, "spacer")}
        needed |= {icons.FOLDER, icons.FILE, icons.LOOSE}
        missing = sorted(name for name in needed if icons.file_of(name) is None)
        self.assertEqual([], missing, "icons the code uses that the theme does not draw (add them to tools/make_icons.py)")

    def test_the_files_are_what_the_script_draws(self):
        # tools/make_icons.py is the source of the icons: a file edited by hand, or a script that was not run, shows here
        spec = importlib.util.spec_from_file_location("make_icons", os.path.join(ROOT, "tools", "make_icons.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        drawn = module.render()
        on_disk = {f"scalable/{context}/{name}" for context, name in theme_files()}
        self.assertEqual(set(drawn), on_disk)
        for relative, text in drawn.items():
            with open(os.path.join(THEME, relative), encoding="utf-8") as handle:
                self.assertEqual(text, handle.read(), f"{relative} differs: run python3 tools/make_icons.py")

    def test_no_icon_is_the_same_shape_twice_under_different_names_without_a_reason(self):
        # a name for each use is fine (list-add and value-increase), but a file that is empty or a copy by mistake is not
        seen = {}
        for context, name in theme_files():
            with open(os.path.join(THEME, "scalable", context, name), encoding="utf-8") as handle:
                body = handle.read()
            seen.setdefault(body, []).append(name)
        allowed = {frozenset(group) for group in (
            ("edit-find-symbolic.svg", "system-search-symbolic.svg"),
            ("list-add-symbolic.svg", "value-increase-symbolic.svg"),
            ("list-remove-symbolic.svg", "value-decrease-symbolic.svg"),
            ("go-next-symbolic.svg", "pan-end-symbolic.svg", "pan-start-symbolic-rtl.svg"),
            ("go-previous-symbolic.svg", "pan-start-symbolic.svg", "pan-end-symbolic-rtl.svg"),
        )}
        for names in seen.values():
            if len(names) > 1:
                self.assertIn(frozenset(names), allowed, f"{names} are the same drawing")


class ToneTests(unittest.TestCase):
    def test_a_tone_is_a_colour_of_the_palette_in_both_modes(self):
        for mode in ("light", "dark"):
            colours = frame_theme.tone_colours(mode, palette(mode, "blend"))
            self.assertEqual({"run", "stop", "debug", "attention", "accent"}, set(colours))
            for name, colour in colours.items():
                self.assertRegex(colour, r"^#[0-9a-fA-F]{6}$", name)

    def test_every_tone_the_toolbar_uses_has_a_colour(self):
        tones = {item.tone for item in TOOLBAR if item not in (None, "spacer") and item.tone}
        self.assertTrue(tones)
        self.assertLessEqual(tones, set(frame_theme.tone_colours("light", palette("light", "blend"))))

    def test_the_run_icon_is_green_and_the_stop_icon_is_red_in_both_modes(self):
        for mode in ("light", "dark"):
            colours = frame_theme.tone_colours(mode, palette(mode, "blend"))
            red, green, _blue = (int(colours["run"][i:i + 2], 16) for i in (1, 3, 5))
            self.assertGreater(green, red, f"run is not green in {mode}")
            red, green, _blue = (int(colours["stop"][i:i + 2], 16) for i in (1, 3, 5))
            self.assertGreater(red, green, f"stop is not red in {mode}")

    def test_the_css_colours_the_buttons_of_the_toolbar_by_their_tone(self):
        css = frame_theme.frame_css("light", "blend")
        for tone in ("run", "stop", "debug", "attention"):
            self.assertIn(f"button.tone-{tone} {{ color: ", css)


def hex_rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def pixels_of(widget):
    """The pixels of a widget as GTK draws it: (width, height, function (x, y) -> (red, green, blue, alpha))."""
    gi.require_version("Gsk", "4.0")
    gi.require_version("Graphene", "1.0")
    from gi.repository import Graphene  # noqa: E402

    snapshot = Gtk.Snapshot()
    paintable = Gtk.WidgetPaintable.new(widget)
    # The size of the paintable is the border box (get_width() is the content box, without padding and border), and the picture
    # is that box, not the part of it that is painted: a flat button that paints nothing has pixels all the same.
    width, height = paintable.get_intrinsic_width(), paintable.get_intrinsic_height()
    paintable.snapshot(snapshot, width, height)
    viewport = Graphene.Rect().init(0, 0, width, height)
    texture = widget.get_native().get_renderer().render_texture(snapshot.to_node(), viewport)
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write_bytes(texture.save_to_png_bytes())
    loader.close()
    pixbuf = loader.get_pixbuf()
    data, stride, channels = pixbuf.get_pixels(), pixbuf.get_rowstride(), pixbuf.get_n_channels()

    def at(x, y):
        offset = y * stride + x * channels
        return tuple(data[offset:offset + channels])

    return pixbuf.get_width(), pixbuf.get_height(), at


def painted(widget, least=40):
    """The pixels a widget paints that are not nearly transparent (alpha of at least ``least`` of 255): (red, green, blue, alpha).
    The colour of a pixel that is almost transparent is rounded too coarsely to tell."""
    width, height, at = pixels_of(widget)
    return [at(x, y) for y in range(height) for x in range(width) if at(x, y)[3] >= least]


def near(pixel, colour, tolerance=14):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel[:3], colour))


def button_image(frame, icon):
    """The image inside the button of the frame that shows ``icon``: what the icon itself paints, without the button's own colours."""
    for widget in walk(frame):
        if isinstance(widget, Gtk.Button) and widget.get_icon_name() == icon:
            image = widget.get_first_child()
            assert isinstance(image, Gtk.Image), f"the button of {icon} has no image"
            return image
    raise AssertionError(f"no button with the icon {icon}")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class FrameIconTests(FrameTestCase):
    def test_the_frame_draws_its_icons_from_its_own_theme(self):
        frame = self.frame()
        settings = Gtk.Settings.get_for_display(frame.get_display())
        self.assertEqual(icons.THEME, settings.get_property("gtk-icon-theme-name"))
        self.assertIn(icons.SEARCH_PATH, Gtk.IconTheme.get_for_display(frame.get_display()).get_search_path())

    def test_every_icon_the_frame_uses_is_the_file_of_our_theme(self):
        frame = self.frame()
        theme = Gtk.IconTheme.get_for_display(frame.get_display())
        needed = set(names_in_the_frame_code()) | set(icons.GTK_NAMES)
        needed |= {item.icon for item in TOOLBAR if item not in (None, "spacer")}
        needed |= {icons.FOLDER, icons.FILE, icons.LOOSE}
        for name in sorted(needed):
            with self.subTest(icon=name):
                paintable = theme.lookup_icon(name, None, 16, 1, Gtk.TextDirection.LTR, 0)
                found = paintable.get_file()
                self.assertIsNotNone(found, f"{name} is not a file: it is not from a theme folder")
                self.assertTrue(found.get_path().startswith(icons.THEME_FOLDER),
                                f"{name} comes from {found.get_path()}, not from our theme")

    def test_the_icons_that_are_on_screen_are_all_from_our_theme(self):
        # every image of the frame (toolbar, tabs, buttons) and every icon of the tree rows
        frame = self.frame([write(self.folder, "a.txt", "x\n")])
        pump_until(lambda: False, timeout=0.5)
        theme = Gtk.IconTheme.get_for_display(frame.get_display())
        shown = set()
        for widget in walk(frame):
            # (the tooltip window of GTK keeps a hidden image that shows image-missing until a tooltip has an icon)
            if isinstance(widget, (Gtk.Image, Gtk.Button)) and widget.get_icon_name() and widget.get_mapped():
                shown.add(widget.get_icon_name())

        def collect(model, _path, iterator):
            shown.add(model[iterator][2])
            return False

        frame.tree_store.foreach(collect)
        shown.discard("")
        self.assertTrue(shown)
        for name in sorted(shown):
            with self.subTest(icon=name):
                found = theme.lookup_icon(name, None, 16, 1, Gtk.TextDirection.LTR, 0).get_file()
                self.assertIsNotNone(found)
                self.assertTrue(found.get_path().startswith(icons.THEME_FOLDER), f"{name} is {found.get_path()}")

    def test_a_toolbar_icon_is_painted_in_its_tone_and_the_others_in_the_colour_of_the_text(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame(mode=mode)
                pump_until(lambda: False, timeout=0.4)
                colours = palette(mode, "blend")
                tones = frame_theme.tone_colours(mode, colours)
                for item in TOOLBAR:
                    if item in (None, "spacer"):
                        continue
                    wanted = hex_rgb(tones[item.tone]) if item.tone else hex_rgb(colours["chrome_text"])
                    pixels = painted(button_image(frame, item.icon))
                    self.assertGreater(len(pixels), 10, f"{item.icon} paints (almost) nothing")
                    wrong = [pixel for pixel in pixels if not near(pixel, wanted)]
                    self.assertEqual([], wrong[:3], f"{item.icon} in {mode} is not painted in {wanted} ({item.tone or 'text'})")

    def test_the_arrow_of_a_submenu_is_in_the_colour_of_the_text_not_red(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                frame = self.frame([write(self.folder, f"{mode}.txt", "x\n")], mode=mode)
                pump_until(lambda: False, timeout=0.5)
                popup = next(widget for widget in walk(frame) if isinstance(widget, Gtk.Popover)
                             and any(isinstance(label, Gtk.Label) and label.get_label() == "Multiple Cursors"
                                     for label in walk(widget)))
                popup.popup()
                is_arrow = lambda w: w.get_css_name() == "arrow" and w.get_mapped() and w.get_width() > 0  # noqa: E731
                self.assertTrue(pump_until(lambda: any(is_arrow(w) for w in walk(popup)), timeout=5))
                text = hex_rgb(palette(mode, "blend")["chrome_text"])
                for arrow in [w for w in walk(popup) if is_arrow(w)]:
                    pixels = painted(arrow, least=30)
                    self.assertTrue(pixels, "the arrow paints nothing")
                    self.assertEqual([], [pixel for pixel in pixels if not near(pixel, text, 40)][:3],
                                     f"the arrow is not in the colour of the text {text} in {mode}")
                popup.popdown()

    def test_the_close_button_of_a_tab_is_in_the_colour_of_the_text(self):
        frame = self.frame([write(self.folder, "t.txt", "x\n")])
        pump_until(lambda: False, timeout=0.5)
        text = hex_rgb(palette("light", "blend")["chrome_text"])
        pixels = painted(button_image(frame, "window-close-symbolic"))
        self.assertGreater(len(pixels), 10)
        self.assertEqual([], [pixel for pixel in pixels if not near(pixel, text)][:3])


if __name__ == "__main__":
    unittest.main()
