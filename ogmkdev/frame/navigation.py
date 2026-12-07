"""The frame as the host of the mouse in the editors: the things under it (``things.py``), the timer that takes what it did
(``pointer.py``), and the few things the frame is asked to do for them: open a place, open it beside, list definitions and usages,
copy, and show the toasts of what the mouse rests on (``toasts.py``).

``Frame`` is a ``Navigator`` for the things and a ``Host`` for ``Pointers`` by having these methods; nothing is registered.
"""

from __future__ import annotations

import dataclasses
import traceback
from typing import Any, Sequence

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ogmkdev.kit.interact import Place, Pointer  # noqa: E402
from . import things  # noqa: E402
from .howl import PointerEvent  # noqa: E402
from .pointer import Pointers  # noqa: E402
from .toasts import ToastPopup  # noqa: E402

POINTER_INTERVAL_MS = 80  # how often the editors are asked what the mouse did: quick enough for an underline that follows it


def _widgets(widget):
    """The widget and all its descendants."""
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from _widgets(child)
        child = child.get_next_sibling()


class NavigationMixin:
    """Window methods; uses ``editors``, ``manage``, ``area``, ``index``, ``open_file``, ``set_status``, ``_markup_enabled``,
    ``_show_symbols``, ``_usages_of`` and ``_ensure_index``."""

    _pointer_source = 0

    def _install_pointers(self) -> None:
        """The things the mouse can touch are provided to the surface of the application, and the mouse of the editors is
        taken from now on."""
        surface = self.manage.surface
        surface.provide("file-links", things.file_links_at(self._markup_enabled, self))
        surface.provide("definitions", things.definitions_at(lambda: getattr(self, "index", None), self._markup_enabled, self))
        # while a dialog is open (the windows facade has it as a modal window) no toast comes up
        self.toasts = ToastPopup(self._text_area_of, self, lambda: self.manage.windows.modal() is not None,
                                 pressed=lambda: self.pointers.dismiss())
        self.pointers = Pointers(self.editors, surface, self, toasts_wanted=self._toasts_wanted)
        self._pointer_source = GLib.timeout_add(POINTER_INTERVAL_MS, self._poll_pointer)

    def editor_paths(self) -> list:
        """The files open in the editors of this window: the mouse of those editors is its own."""
        return [path for path in self.area.pages.values() if path]

    def _stop_pointers(self) -> None:
        if self._pointer_source:
            GLib.source_remove(self._pointer_source)
            self._pointer_source = 0
        toasts = getattr(self, "toasts", None)
        if toasts is not None:
            toasts.close()  # the popover goes before the editor it is parented to

    # ------------------------------------------------------------------------------------------------------- toasts

    def _toasts_wanted(self) -> bool:
        """Whether the documentation next to the mouse is switched on (``ogmkdev_hover_docs``, for the file that is open)."""
        path = self.area.current_path()
        if not path:
            return True
        return self._settings_for(path).custom.get("ogmkdev_hover_docs", "on").strip().lower() != "off"

    def _text_area_of(self, path: str):
        """The widget that the Howl editor of a file draws its text in (the drawing area ``htextview``): a toast is parented to it,
        and the coordinates of a place are its own. Of several editors of the same file the one the mouse is over."""
        found = []
        for page, known in self.area.pages.items():
            if known == path:
                found += [widget for widget in _widgets(page) if widget.has_css_class("htextview")]
        for widget in found:
            if widget.get_state_flags() & Gtk.StateFlags.PRELIGHT:
                return widget
        return found[0] if found else None

    def show_toasts(self, place: Place, toasts: Sequence[Any]) -> None:
        self.toasts.show(place, toasts)

    def hide_toasts(self, grace: bool = False) -> None:
        self.toasts.hide(grace)

    def toast_has_pointer(self) -> bool:
        return self.toasts.visible and self.toasts.has_pointer()

    def _poll_pointer(self) -> bool:
        try:
            self.pointers.poll()
        except Exception:  # a thing that breaks does not end the timer: the next move of the mouse is answered again
            traceback.print_exc()
        return True

    def _follow_click(self, word: str, column: int, line: str) -> None:
        """Ctrl+click on ``word`` at ``column`` of the text ``line`` in the editor that has the focus: what the mouse does for
        it, for a command or a test that has no mouse."""
        status = self.editors.status() or {}
        path = status.get("path") or self.area.current_path() or ""
        place = Place(path=path, line=status.get("line", 0), column=column, word=word, text=line,
                      mode=status.get("here", ""), host=status.get("mode", ""))
        self.pointers.click(PointerEvent("click", place, frozenset({"ctrl"}), 1, 1))

    # ------------------------------------------------------------------------ the place under the mouse

    def _place_at(self, x: float, y: float) -> Place:
        """The place under the pointer in the editor area: the place the mouse rests on in the file that has the focus (its line,
        column, word and text), and where on the screen. Without a mouse over a text it is the file and the position on the
        screen only."""
        self.pointers.poll()
        status = self.editors.status()
        path = status["path"] if status else ""
        rested = self.pointers.place
        if rested is not None and rested.path == path:
            return dataclasses.replace(rested, x=x, y=y)
        return Place(path=path, x=x, y=y)

    # ------------------------------------------------------------------ what the things ask of the frame

    def show_definitions(self, word: str, symbols: Sequence[Any]) -> None:
        self._show_symbols(f"definition(s) of {word}", symbols)

    def open_place(self, path: str, line: int = 0, column: int = 0) -> None:
        self.open_file(path, line, column)

    def open_beside(self, path: str, line: int = 0, column: int = 0) -> None:
        """Opens a place in the pane next to the one in use (the editor area is split to the right when it has one pane). The place is
        shown in that pane also when its file is open in the pane in use or in another one: a second editor shows the file there,
        and the one the place was left from stays as it was. What no editor shows (a folder, an image: the Preview page has it) makes
        no pane, and a pane that was made for a file that could not be opened goes again."""
        area = self.area
        if not self.opens_in_an_editor(path):
            self.open_file(path, line, column)
            return
        made = len(area.panes) < 2
        pane = area.beside()
        if not self.open_file(path, line, column, pane=pane) and made:
            area.close_pane(pane)

    def find_usages_of(self, name: str) -> None:
        self._usages_of(name)

    def copy_text(self, text: str) -> None:
        provider = Gdk.ContentProvider.new_for_bytes("text/plain;charset=utf-8", GLib.Bytes.new(text.encode("utf-8")))
        Gdk.Display.get_default().get_clipboard().set_content(provider)
        self.set_status(f"copied to the clipboard: {text}")

    def nothing_to_follow(self, pointer_: Pointer) -> None:
        """A Ctrl+click on a word that nothing in the index or the text leads from."""
        self._ensure_index()  # the first question starts the index that has not been built yet
        word = pointer_.place.word
        self.set_status(f"no definition of {word} in the folder" if word else "nothing to follow there")
