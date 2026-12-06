"""The GTK side of the facades in ``ogmkdev.manage``: the real windows (``GtkToolkit``) and the real questions (``GtkDialogs``).

The kits and the facades know no toolkit. A window is a ``Window`` with a ``Geometry``, a question is a ``Message``,
``Confirm``, ``Text``, ``Choice``, ``Folder`` or ``File``. What makes and shows them lives here, and the rest of the frame does
not build a dialog of its own for a question:

* ``GtkToolkit`` makes the ``Gtk.Window`` of a ``Window`` (transient for the main window, modal when the window is), reads where a
  window is now, and tells the windows facade when the user closes one.
* ``GtkDialogs`` shows a question as the dialog that fits it: an alert for a message and for a yes or no, a small window for a line
  of text (with the check of the question under the entry) or a choice, the native chooser of the system for a folder or a file.
  The answer goes to the function that came with the question, once; a dialog that is dismissed answers ``None``.

A dialog is made over the window that is in use (a settings dialog that asks for a folder is the parent of the folder chooser, so
the chooser does not come up behind it), and the dialogs that wait for an answer are kept in ``open`` while they wait.
"""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from ..kit.dialogs import Answer, Choice, Confirm, File, Folder, Message, Request, Text, check  # noqa: E402
from ..kit.windows import Geometry, Window  # noqa: E402

DIALOG_WIDTH = 440  # a window that asks for a line of text or a choice

# asks for a folder: ``(title, accept, on_chosen)``, ``on_chosen`` is given the path (nothing is called when the question is dismissed)
FolderChooser = Callable[[str, str, Callable[[str], None]], None]


def margins(widget: Gtk.Widget, size: int) -> None:
    """The same space on every side of a widget."""
    for side in ("start", "end", "top", "bottom"):
        getattr(widget, f"set_margin_{side}")(size)


# --------------------------------------------------------------------------------------------------------- the windows


class GtkToolkit:
    """Makes the windows of the windows facade. ``main`` is the window the others belong to: a dialog or a tool window is
    transient for it, so it stays above it and closes its place in the task list."""

    def __init__(self, main: Gtk.Window) -> None:
        self.main = main

    def create(self, window: Window, geometry: Geometry) -> Gtk.Window:
        made = Gtk.Window(title=window.title, modal=window.modal)
        if window.kind != "main":
            made.set_transient_for(self.main)
        if window.kind == "popup":
            made.set_decorated(False)
        if window.kind == "tool":
            made.add_css_class("ogmkdev-frame")  # a tool window holds the tools of the frame: they look as they do there
        made.set_default_size(geometry.width, geometry.height)
        if geometry.maximized:
            made.maximize()
        return made

    def present(self, handle: Gtk.Window) -> None:
        handle.present()

    def destroy(self, handle: Gtk.Window) -> None:
        handle.destroy()

    def geometry(self, handle: Gtk.Window) -> Optional[Geometry]:
        """The size of the window as it is shown, or as it was asked for while it is not shown yet. GTK 4 does not tell where a
        window is on the screen: the place stays -1, the window system decides."""
        maximized = bool(handle.is_maximized())
        width, height = handle.get_width(), handle.get_height()
        if maximized or width < 1 or height < 1:  # the size to come back to, not the size of the screen
            width, height = handle.get_default_size()
        if width < 1 or height < 1:
            return None
        return Geometry(-1, -1, width, height, maximized)

    def alive(self, handle: Gtk.Window) -> bool:
        """A window that is closed or destroyed is no toplevel any more. GTK 4 says ``destroy`` only when the last reference to
        the window is dropped, and the facade holds one, so the list of the toplevels is what tells."""
        return handle in Gtk.Window.list_toplevels()

    def watch(self, handle: Gtk.Window, closing: Callable[[], None]) -> None:
        """``closing`` is called when the user asks to close the window (its close button, Escape, the task bar), while the window
        still has the size it has."""
        def asked(_window: Gtk.Window) -> bool:
            closing()
            return False  # the window may close

        handle.connect("close-request", asked)


# --------------------------------------------------------------------------------------------------------- the questions


class GtkDialogs:
    """The backend of the dialogs facade that shows the questions as GTK dialogs over the window in use."""

    def __init__(self, main: Gtk.Window) -> None:
        self.main = main
        self.open: List[Any] = []  # the dialogs that wait for an answer, the latest last

    def parent(self) -> Gtk.Window:
        """The window a question is asked over: the one the user is working in, else the main window."""
        for window in Gtk.Window.list_toplevels():
            if isinstance(window, Gtk.Window) and window.get_visible() and window.is_active():
                return window
        return self.main

    def show(self, request: Request, answer: Answer) -> None:
        if isinstance(request, Message):
            self._alert(request.title, request.text, [("OK", True)], answer)
        elif isinstance(request, Confirm):
            self._alert(request.title, request.text, [(request.no, None), (request.yes, True)], answer)
        elif isinstance(request, Text):
            self._ask_text(request, answer)
        elif isinstance(request, Choice):
            self._ask_choice(request, answer)
        elif isinstance(request, (Folder, File)):
            self._choose(request, answer)
        else:  # a question this backend does not know is no answer, and it does not keep the program waiting
            answer(None)

    def _keep(self, dialog: Any) -> None:
        self.open.append(dialog)

    def _forget(self, dialog: Any) -> None:
        if dialog in self.open:
            self.open.remove(dialog)

    # ------------------------------------------------------------------------------------------ message, yes or no

    def _alert(self, title: str, detail: str, buttons: Sequence[Tuple[str, Any]], answer: Answer) -> None:
        """An alert with one button for every ``(label, answer)``; Escape is the first button, which is the default too (a
        yes or no that is dismissed is a no)."""
        alert = Gtk.AlertDialog()
        alert.set_message(title)
        alert.set_detail(detail)
        alert.set_buttons([label for label, _value in buttons])
        alert.set_cancel_button(0)
        alert.set_default_button(0)
        self._keep(alert)

        def chosen(source: Gtk.AlertDialog, result: Gio.AsyncResult) -> None:
            self._forget(alert)
            try:
                index = source.choose_finish(result)
            except GLib.Error:  # the window was closed or the parent went away
                answer(None)
                return
            answer(buttons[index][1] if 0 <= index < len(buttons) else None)

        alert.choose(self.parent(), None, chosen)

    # ------------------------------------------------------------------------------------------ a line, a choice

    def _prompt(self, title: str, label: str, control: Gtk.Widget, value: Callable[[], Any], answer: Answer,
                problem: Optional[Callable[[], Optional[str]]] = None,
                watch: Optional[Callable[[Callable[..., None], Callable[..., None]], None]] = None) -> Gtk.Window:
        """A window with the label, one control, Cancel and OK. ``problem`` says what is wrong with the control now (None: nothing;
        an empty text: OK has to wait but there is nothing to tell), and OK waits until nothing is. ``watch`` is given two functions,
        the one that asks the problem again (to call when the control changes) and the one that presses OK for the control (Enter).
        The window answers once: the value of the control for OK, None for anything else."""
        window = Gtk.Window(title=title, transient_for=self.parent(), modal=True)
        window.set_default_size(DIALOG_WIDTH, 1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        margins(box, 12)
        box.append(Gtk.Label(label=label, xalign=0, wrap=True))
        box.append(control)
        trouble = Gtk.Label(xalign=0, wrap=True, visible=False)
        trouble.add_css_class("ogmkdev-problem")
        box.append(trouble)
        cancel = Gtk.Button(label="Cancel")
        ok = Gtk.Button(label="OK")
        ok.add_css_class("suggested-action")
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, halign=Gtk.Align.END)
        buttons.append(cancel)
        buttons.append(ok)
        box.append(buttons)
        window.set_child(box)
        window.set_default_widget(ok)

        answered = [False]

        def finish(given: Any) -> None:
            if answered[0]:
                return
            answered[0] = True
            self._forget(window)
            window.destroy()  # the window is gone before the answer is acted on (an answer may ask the next question)
            answer(given)

        def refresh(*_args: Any) -> None:
            found = problem() if problem is not None else None
            trouble.set_text(found or "")
            trouble.set_visible(bool(found))
            ok.set_sensitive(found is None)

        def accept(*_args: Any) -> None:
            refresh()
            if ok.get_sensitive():
                finish(value())

        def dismissed(*_args: Any) -> bool:  # closed with its close button, or gone in another way: no answer
            if not answered[0]:
                answered[0] = True
                self._forget(window)
                answer(None)
            return False  # the window closes

        def key(_controller: Gtk.EventControllerKey, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> bool:
            if keyval == Gdk.KEY_Escape:
                finish(None)
                return True
            return False

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", key)
        window.add_controller(keys)
        cancel.connect("clicked", lambda _button: finish(None))
        ok.connect("clicked", accept)
        window.connect_after("close-request", dismissed)  # GTK 4 says "destroy" late (see GtkToolkit.alive): this is the time
        if watch is not None:
            watch(refresh, accept)
        refresh()
        self._keep(window)
        window.present()
        return window

    def _ask_text(self, request: Text, answer: Answer) -> None:
        entry = Gtk.Entry(text=request.default)

        def problem() -> Optional[str]:
            text = entry.get_text()
            if not text.strip() and not request.empty:
                return ""  # there is nothing to answer yet
            return check(request, text)

        def watch(refresh: Callable[..., None], accept: Callable[..., None]) -> None:
            entry.connect("changed", refresh)
            entry.connect("activate", accept)  # Enter is OK, and OK waits for the check as the button does

        self._prompt(request.title, request.label, entry, entry.get_text, answer, problem, watch)
        entry.grab_focus()

    def _ask_choice(self, request: Choice, answer: Answer) -> None:
        options = list(request.options)
        dropdown = Gtk.DropDown.new_from_strings(options)
        if 0 <= request.default < len(options):
            dropdown.set_selected(request.default)

        def picked() -> Optional[str]:
            index = dropdown.get_selected()
            return options[index] if 0 <= index < len(options) else None

        self._prompt(request.title, request.label, dropdown, picked, answer)

    # ------------------------------------------------------------------------------------------ a folder, a file

    def _choose(self, request: Any, answer: Answer) -> None:
        """The chooser of the system. A file to save is asked for with ``save``, a place to look in with ``start``."""
        if isinstance(request, Folder):
            action = Gtk.FileChooserAction.SELECT_FOLDER
        else:
            action = Gtk.FileChooserAction.SAVE if request.save else Gtk.FileChooserAction.OPEN
        native = Gtk.FileChooserNative.new(request.title, self.parent(), action, request.accept, "Cancel")
        if request.start:
            native.set_current_folder(Gio.File.new_for_path(request.start))
        if isinstance(request, File) and request.save and request.name:
            native.set_current_name(request.name)
        self._keep(native)

        def responded(chooser: Gtk.FileChooserNative, response: int) -> None:
            self._forget(native)
            chosen = chooser.get_file() if response == Gtk.ResponseType.ACCEPT else None
            path = chosen.get_path() if chosen is not None else None
            chooser.destroy()  # it lets go of the window it is transient for: that window may close before this object is freed
            answer(path)

        native.connect("response", responded)
        native.show()


class OwnFolderChooser:
    """How a window asks for a folder where the frame's dialogs are not at hand (the start window comes up before there is a frame,
    and a settings or links dialog that is made on its own). The chooser is made over ``owner``, by dialogs of its own that live as
    long as this object does: ``dialogs`` can be replaced by anything that shows a question."""

    def __init__(self, owner: Gtk.Window) -> None:
        self.dialogs: Any = GtkDialogs(owner)

    def __call__(self, title: str, accept: str, on_chosen: Callable[[str], None]) -> None:
        def answered(path: Optional[str]) -> None:
            if path:
                on_chosen(path)

        self.dialogs.show(Folder(title, accept), answered)
