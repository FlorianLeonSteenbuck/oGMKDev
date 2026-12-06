"""The frame as the host of the mouse in the editors: the things under it (``things.py``), the timer that takes what it did
(``pointer.py``), and the few things the frame is asked to do for them: open a place, open it beside, list definitions and usages,
copy.

``Frame`` is a ``Navigator`` for the things and a ``Host`` for ``Pointers`` by having these methods; nothing is registered.
"""

from __future__ import annotations

import dataclasses
import traceback
from typing import Any, Sequence

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib  # noqa: E402

from ogmkdev.kit.interact import Place, Pointer  # noqa: E402
from . import things  # noqa: E402
from .howl import PointerEvent  # noqa: E402
from .pointer import Pointers  # noqa: E402

POINTER_INTERVAL_MS = 80  # how often the editors are asked what the mouse did: quick enough for an underline that follows it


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
        self.pointers = Pointers(self.editors, surface, self)
        self._pointer_source = GLib.timeout_add(POINTER_INTERVAL_MS, self._poll_pointer)

    def editor_paths(self) -> list:
        """The files open in the editors of this window: the mouse of those editors is its own."""
        return [path for path in self.area.pages.values() if path]

    def _stop_pointers(self) -> None:
        if self._pointer_source:
            GLib.source_remove(self._pointer_source)
            self._pointer_source = 0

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
        """Opens a place in the pane next to the one in use (the editor area is split to the right when it has one pane)."""
        area = self.area
        if len(area.panes) < 2:
            area.split_right()
        else:
            area.active = area.panes[(area.panes.index(area.active) + 1) % len(area.panes)]
        self.open_file(path, line, column)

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
