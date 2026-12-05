"""The mouse in the Howl editors, for the frame: what rests under it is underlined, and the clicks that are taken go to the things.

The editors do not know what a word means: the index, the settings and the files are in the frame. So the editors only say
where the mouse rests (``hover``) and which clicks the things under it take (``click``), and the frame answers with what it found
there. This module is that answer, and it is the whole of the "event logic" of the mouse: it asks the ``Surface`` of the
application (``ogmkdev.kit.interact``) for the things at the place, and the things say themselves what they can do.

    hover   the things at the place give the stretches to underline, the mouse cursor and the gestures they take; the editor
            marks the stretches and, while the mouse stays on them, keeps the gestures for the things (an Alt+click, a
            Ctrl+Shift+click and the column gestures stay the editor's own: they make carets, no thing can take them)
    click   the things at the place answer the gesture (``ctrl_click``, ``middle_click`` ...) with a reaction: ``Go`` opens a
            place, ``Copy`` copies, ``Do`` runs something, a ``Toast`` is said in the status line

The module knows no toolkit: the frame is the ``Host`` that opens, copies and says. It is polled (``poll``) by a timer of the
frame, because the editors queue what the mouse does and the frame takes it (there is no callback from Lua to Python).
"""

from __future__ import annotations

from typing import Any, List, Optional

try:  # typing.Protocol is there from Python 3.8
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

from ..kit.interact import VERB_CLICK, Copy, Do, Go, Place, Pointer, Reaction, Surface, Toast, Touch
from .howl import PointerEvent


class Host(Protocol):
    """What the frame does for the mouse."""

    def open_place(self, path: str, line: int = 0, column: int = 0) -> None:
        """Opens a file at a place."""

    def copy_text(self, text: str) -> None:
        """Puts text on the clipboard."""

    def set_status(self, text: str) -> None:
        """Says something in the status line."""

    def nothing_to_follow(self, pointer_: Pointer) -> None:
        """A click that was meant to follow something (a Ctrl+click on a word) found nothing there to follow."""

    def editor_paths(self) -> List[str]:
        """The files that are open in the editors of the host: only the mouse of those editors is its own (the Howl library is
        one for the process, so the events of two windows are in one queue)."""


class Pointers:
    """The mouse of the Howl editors and the things under it."""

    def __init__(self, editors: Any, surface: Surface, host: Host) -> None:
        self.editors = editors
        self.surface = surface
        self.host = host
        self.touch: Optional[Touch] = None  # what is under the mouse now; None when it is off the text
        self.place: Optional[Place] = None  # where the mouse rests; None when it is off the text

    # ---------------------------------------------------------------------------------------------- what comes in

    def poll(self) -> int:
        """Takes what the mouse did in the editors of the host since the last call and answers it. The number of events."""
        paths = getattr(self.host, "editor_paths", None)
        events = self.editors.take_pointer(paths() if paths is not None else None)
        for event in events:
            self.handle(event)
        return len(events)

    def handle(self, event: PointerEvent) -> Optional[Reaction]:
        """One thing the mouse did: where it rests (it answers with the marks), that it left, or a click (the reaction that
        was performed, None when nothing reacted)."""
        if event.kind == "leave":
            self.touch = self.place = None
            return None
        if event.kind == "hover":
            self.hover(event.place)
            return None
        if event.kind == "click":
            return self.click(event)
        return None

    # ---------------------------------------------------------------------------------------------------- hover

    def hover(self, place: Place) -> Touch:
        """The mouse rests at a place: the things there say what is underlined, which mouse cursor shows and which gestures
        they take, and the editor is told."""
        self.place = place
        touch = self.touch = self.surface.touch(place)
        marks = touch.marks()
        if marks:
            verbs = [verb for verb in touch.verbs() if VERB_CLICK.match(verb)]
            self.editors.pointer_marks(place.path, marks, touch.cursor(), verbs)
        return touch

    def menu(self) -> List[Any]:
        """The things under the mouse, for the context menu: each may bring entries of its own. Events that wait are taken
        first, so a menu asked for right after the mouse came is made for the place it is on."""
        self.poll()
        return self.touch.menu() if self.touch is not None else []

    # ---------------------------------------------------------------------------------------------------- clicks

    def click(self, event: PointerEvent) -> Optional[Reaction]:
        """A click that was taken: the things at its place answer it, and what they answer is carried out. A click that was
        meant to follow something and finds nothing is the host's to answer."""
        pointer_ = event.pointer
        reaction = self.surface.touch(event.place).click(pointer_)
        if reaction is None:
            if pointer_.verb() == "ctrl_click":
                self.host.nothing_to_follow(pointer_)
            return None
        self.perform(reaction)
        return reaction

    def perform(self, reaction: Reaction) -> None:
        """Carries out what a thing answered a click with."""
        if isinstance(reaction, Go):
            self.host.open_place(reaction.path, reaction.line, reaction.column)
        elif isinstance(reaction, Copy):
            self.host.copy_text(reaction.text)
        elif isinstance(reaction, Do):
            reaction.run()
        elif isinstance(reaction, Toast):
            self.host.set_status(": ".join(part for part in (reaction.title, reaction.body) if part))
