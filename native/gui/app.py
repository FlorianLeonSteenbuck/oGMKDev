"""The GTK 4 window of the native ogmkdev proof of concept: CPython with PyGObject as the GTK wrapper.

The window asks the backend only through gui/bridge.py. The button sends the text of the editor to the call "todo.scan";
the answer fills the result line. The backend emits "scan.done" while it answers. That event arrives on the thread that
asked, and it is handed to the GTK main loop with GLib.idle_add before the status line changes.

    python3 gui/app.py              the window (needs a display)
    python3 gui/app.py --selftest   scans a sample text, checks the result and the status line, and exits 0 or 1
"""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

import bridge  # noqa: E402
import host  # noqa: E402
import host_native  # noqa: E402

SAMPLE = "x = 1\n# TODO: split this function\ny = 2\n# FIXME: wrong type\n"
APPLICATION_ID = "org.ogmkdev.native.poc"


class Window:
    def __init__(self, application):
        self.calls = bridge.Calls()
        self.events = bridge.Events()
        # OGM_BACKEND=native: the RPython library answers through the glue; otherwise the Python backend does
        if os.environ.get("OGM_BACKEND") == "native":
            host_native.install(bridge.CONTROLS)
        else:
            host.install(self.calls, self.events)
        self.events.listen("scan.done", self._scan_done)

        self.window = Gtk.ApplicationWindow(application=application, title="ogmkdev native (proof of concept)")
        self.window.set_default_size(760, 520)

        self.editor = Gtk.TextView()
        self.editor.set_monospace(True)
        self.editor.get_buffer().set_text(SAMPLE, -1)
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_child(self.editor)

        self.button = Gtk.Button(label="Scan TODOs")
        self.button.connect("clicked", lambda _button: self.scan())
        self.result = Gtk.Label(xalign=0)
        self.result.set_selectable(True)
        self.status = Gtk.Label(xalign=0)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.append(scroller)
        box.append(self.button)
        box.append(self.result)
        box.append(self.status)
        self.window.set_child(box)
        self.window.present()

    def text(self):
        buffer = self.editor.get_buffer()
        start, end = buffer.get_bounds()
        return buffer.get_text(start, end, False)

    def scan(self):
        answer = self.calls.call("todo.scan", self.text())
        if isinstance(answer, bridge.Failure):
            self.status.set_text(f"scan failed: {answer}")
            return
        self.result.set_text(answer if answer else "no TODO-like line in the text")

    def _scan_done(self, payload):
        # the event arrives on the thread that asked (here the GTK thread too); the widgets change in the main loop
        GLib.idle_add(self._show_status, payload)

    def _show_status(self, payload):
        self.status.set_text(f"scan done: {payload} hit(s)")
        return False


def main(argv):
    selftest = "--selftest" in argv
    application = Gtk.Application(application_id=APPLICATION_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
    outcome = {"ok": False}

    def on_activate(app):
        window = Window(app)
        if not selftest:
            return
        window.scan()

        def check():
            result = window.result.get_text()
            status = window.status.get_text()
            outcome["ok"] = "TODO" in result and "FIXME" in result and status == "scan done: 2 hit(s)"
            if outcome["ok"]:
                print("selftest ok", flush=True)
            else:
                print(f"selftest FAILED: result {result!r}, status {status!r}", flush=True)
            app.quit()
            return False

        GLib.timeout_add(300, check)

    application.connect("activate", on_activate)
    application.run([sys.argv[0]])
    if selftest:
        return 0 if outcome["ok"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
