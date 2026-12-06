"""Set-up shared by the frame tests: a GTK 4 application, a temporary project folder, the frames a test opens
(closed afterwards), and waiting for the GLib main loop. Each test has its own data, cache and configuration
folders, so the local history, the index cache and the global settings of the frame never touch the user's.

The frame needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; GTK_AVAILABLE tells.
This module is not a test module (its name has no test_ prefix).
"""

import os
import tempfile
import time
import unittest

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, GLib, Gtk  # noqa: E402

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf  # noqa: E402

    from ogmkdev.frame.howl import LIBRARY  # noqa: E402
    from ogmkdev.frame.window import Frame  # noqa: E402

    GTK_AVAILABLE = bool(os.environ.get("DISPLAY")) and os.path.isfile(LIBRARY)
except Exception:  # pragma: no cover - reported as a skip
    GTK_AVAILABLE = False

SKIP_REASON = "needs GTK 4, a display and libhowl.so"
APPLICATION_ID = "org.ogmkdev.test.frame"


def pump_until(predicate, timeout=30.0) -> bool:
    """Runs the GLib main loop until ``predicate`` holds or the timeout passes."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        if predicate():
            return True
        time.sleep(0.02)
    return False


def isolate_user_folders(case: unittest.TestCase) -> None:
    """Gives a test its own data, cache and configuration folders for as long as it runs. A frame writes its local history, its index
    cache, its global settings, the layout of its tools and the places of its windows there: that never touches the user's."""
    saved = {name: os.environ.get(name) for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME")}
    folders = []
    for name in saved:
        folder = tempfile.TemporaryDirectory()
        folders.append(folder)
        os.environ[name] = folder.name

    def restore() -> None:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for folder in folders:
            folder.cleanup()

    case.addCleanup(restore)


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def line_of(path, marker):
    with open(path, encoding="utf-8") as handle:
        for number, text in enumerate(handle, 1):
            if marker in text:
                return number
    raise AssertionError(marker)


def walk(widget):
    """The widget and all its descendants."""
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from walk(child)
        child = child.get_next_sibling()


class FrameTestCase(unittest.TestCase):
    """A project folder (``self.folder``), the frames a test opens, and the data and cache folders of the test."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self._directory.name, "project")
        os.makedirs(self.folder)
        self._data = tempfile.TemporaryDirectory()
        self._cache = tempfile.TemporaryDirectory()
        self._config = tempfile.TemporaryDirectory()
        self._environment = {name: os.environ.get(name)
                             for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME")}
        os.environ["XDG_DATA_HOME"] = self._data.name  # the local history of the frames goes here
        os.environ["XDG_CACHE_HOME"] = self._cache.name  # the index cache goes here
        os.environ["XDG_CONFIG_HOME"] = self._config.name  # the global settings go here
        self.app = Gtk.Application(application_id=APPLICATION_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.app.register(None)
        self._frames = []

    def tearDown(self):
        for frame in self._frames:
            frame.close()  # stops the frame's status poll and autosave
        for name, value in self._environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self._data.cleanup()
        self._cache.cleanup()
        self._config.cleanup()
        self._directory.cleanup()

    def frame(self, files=(), mode="light", scheme="blend", autosave=None, clear_index=False):
        """A frame on the project folder with ``files`` open, shown and running (its Howl editors are up)."""
        frame = Frame(self.app, self.folder, list(files), mode, scheme, autosave=autosave, clear_index=clear_index)
        self._frames.append(frame)
        frame.present()
        self.assertTrue(pump_until(lambda: frame.editors.status() is not None, timeout=40))
        return frame

    def wait_for_index(self, frame, *names):
        """Until the frame's index knows every class of ``names`` (full names, as the index keeps them)."""
        known = lambda: all(any(symbol.name == name for symbol in frame.index.symbols) for name in names)
        self.assertTrue(pump_until(known, timeout=90), f"the index does not know {names}")

    def wait_for_file(self, frame, path):
        """Until the open file of the frame is ``path`` (the tab that is shown)."""
        self.assertTrue(pump_until(lambda: frame.area.current_path() == path, timeout=10),
                        f"{path} is not the open file")

    def focus(self, frame, path):
        """Makes the Howl editor of ``path`` the current one: the one that commands and the status line act on.
        Howl is one process, so an editor of an earlier test may still hold the focus."""
        frame.open_file(path)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == path, timeout=10),
                        f"{path} is not the current editor")


class Pixels:
    """The pixels of a widget as GTK draws it (no screenshot tool, no window manager): ``pixels[x, y]`` is (red, green, blue)."""

    def __init__(self, pixbuf) -> None:
        self.width, self.height = pixbuf.get_width(), pixbuf.get_height()
        self._data = pixbuf.get_pixels()
        self._stride = pixbuf.get_rowstride()
        self._channels = pixbuf.get_n_channels()

    def __getitem__(self, position):
        x, y = position
        offset = y * self._stride + x * self._channels
        return self._data[offset], self._data[offset + 1], self._data[offset + 2]


def window_pixels(widget) -> "Pixels":
    """The widget (usually the frame) as it is drawn now, rendered by GTK itself."""
    gi.require_version("Gsk", "4.0")
    paintable = Gtk.WidgetPaintable.new(widget)
    snapshot = Gtk.Snapshot()
    paintable.snapshot(snapshot, widget.get_width(), widget.get_height())
    texture = widget.get_native().get_renderer().render_texture(snapshot.to_node(), None)
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write_bytes(texture.save_to_png_bytes())
    loader.close()
    return Pixels(loader.get_pixbuf())


def x11_origin(frame):
    """(xid, x, y) of the window of a frame on the X server (the tests run on Xvfb, where no window manager moves it), or None."""
    import subprocess

    try:
        gi.require_version("GdkX11", "4.0")
        from gi.repository import GdkX11

        xid = GdkX11.X11Surface.get_xid(frame.get_surface())
    except (ImportError, ValueError, AttributeError, TypeError):
        return None
    shown = subprocess.run(["xdotool", "getwindowgeometry", "--shell", str(xid)], capture_output=True, text=True).stdout
    values = dict(line.split("=") for line in shown.split() if "=" in line)
    if "X" not in values or "Y" not in values:
        return None
    return xid, int(values["X"]), int(values["Y"])


def center_in(widget, frame):
    """The middle of a widget in the coordinates of the frame's window."""
    found, bounds = widget.compute_bounds(frame)
    assert found, "the widget is not inside the frame"
    return int(bounds.get_x() + bounds.get_width() / 2), int(bounds.get_y() + bounds.get_height() / 2)


def drag_with_mouse(frame, start, end, while_dragging=None, steps=25) -> bool:
    """A real drag with the mouse: presses at ``start`` (coordinates in the frame), moves to ``end`` in small steps, calls
    ``while_dragging`` with the pointer still down, and releases. False when there is no X window or no xdotool to do it with."""
    import subprocess

    origin = x11_origin(frame)
    if origin is None:
        return False
    xid, left, top = origin

    def xdotool(*args):
        subprocess.run(["xdotool", *map(str, args)], check=False)

    xdotool("windowfocus", xid)
    pump_until(lambda: False, timeout=0.3)
    xdotool("mousemove", left + start[0], top + start[1])
    pump_until(lambda: False, timeout=0.2)
    xdotool("mousedown", 1)
    pump_until(lambda: False, timeout=0.2)
    for step in range(1, steps + 1):
        xdotool("mousemove", left + start[0] + (end[0] - start[0]) * step // steps,
                top + start[1] + (end[1] - start[1]) * step // steps)
        pump_until(lambda: False, timeout=0.04)
    pump_until(lambda: False, timeout=0.3)
    if while_dragging is not None:
        while_dragging()
    xdotool("mouseup", 1)
    pump_until(lambda: False, timeout=0.8)
    return True


def xid_of(frame):
    """The X11 window of a frame (the tests run on Xvfb), or None."""
    try:
        gi.require_version("GdkX11", "4.0")
        from gi.repository import GdkX11

        return GdkX11.X11Surface.get_xid(frame.get_surface())
    except (ImportError, ValueError, AttributeError, TypeError):
        return None


def text_area_of(frame, path):
    """The widget that the Howl editor of ``path`` draws its text in (the drawing area with the css class ``htextview``), or None."""
    for page, known in frame.area.pages.items():
        if known == path:
            for widget in walk(page):
                if widget.has_css_class("htextview"):
                    return widget
    return None


def editor_point(frame, path, line, column):
    """Where the character at a line and column (1-based) of the editor of ``path`` is, as (x, y) in the coordinates of the frame's
    window: the point to move the mouse to. None when the editor does not show such a character."""
    area = text_area_of(frame, path)
    spot = frame.editors.char_xy(path, line, column)
    if area is None or spot is None:
        return None
    found, bounds = area.compute_bounds(frame)
    if not found:
        return None
    return int(bounds.get_x() + spot[0]), int(bounds.get_y() + spot[1])


def _xdotool(*args):
    import subprocess

    subprocess.run(["xdotool", *map(str, args)], check=False)


def move_mouse(frame, point, settle=0.4) -> bool:
    """The mouse pointer goes to a point of the frame's window (coordinates in the window), in two steps, so that the editor sees it
    arrive. False when there is no X window to do it in."""
    origin = x11_origin(frame)
    if origin is None:
        return False
    xid, left, top = origin
    _xdotool("windowfocus", xid)
    pump_until(lambda: False, timeout=0.2)
    _xdotool("mousemove", left + point[0] - 6, top + point[1])
    pump_until(lambda: False, timeout=0.15)
    _xdotool("mousemove", left + point[0], top + point[1])
    pump_until(lambda: False, timeout=settle)
    return True


def click_mouse(frame, point, button=1, modifiers=(), presses=1, settle=0.6) -> bool:
    """A click of the mouse at a point of the frame's window while the keys of ``modifiers`` (xdotool names: ``ctrl``, ``alt``,
    ``shift``) are held; ``presses`` 2 is a double click. False when there is no X window to do it in."""
    if not move_mouse(frame, point):
        return False
    for key in modifiers:
        _xdotool("keydown", key)
    pump_until(lambda: False, timeout=0.1)
    for _ in range(presses):
        _xdotool("click", button)
        pump_until(lambda: False, timeout=0.08)
    for key in reversed(modifiers):
        _xdotool("keyup", key)
    pump_until(lambda: False, timeout=settle)
    return True


def send_keys(frame, *keys, settle=0.5) -> None:
    """Real key presses to the window of the frame, as xdotool names them (``ctrl+alt+j``, ``BackSpace``, ``x``). Under xvfb
    there is no window manager: the window is focused first, and other windows of the process, left by earlier tests, must not
    take the keys. Each key gets ``settle`` seconds of the main loop."""
    import os
    import subprocess

    xid = xid_of(frame)
    if xid is not None:
        windows = [str(xid)]
    else:
        windows = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(os.getpid())],
                                 capture_output=True, text=True).stdout.split()
    for window in windows:
        subprocess.run(["xdotool", "windowfocus", window], check=False, capture_output=True)
    pump_until(lambda: False, timeout=0.4)
    for key in keys:
        subprocess.run(["xdotool", "key", "--clearmodifiers", key], check=False)
        pump_until(lambda: False, timeout=settle)
