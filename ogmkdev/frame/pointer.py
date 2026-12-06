"""The mouse in the Howl editors, for the frame: what rests under it is underlined, and the clicks that are taken go to the things.

The editors do not know what a word means: the index, the settings and the files are in the frame. So the editors only say
where the mouse rests (``hover``) and which clicks the things under it take (``click``), and the frame answers with what it found
there. This module is that answer, and it is the whole of the "event logic" of the mouse: it asks the ``Surface`` of the
application (``ogmkdev.kit.interact``) for the things at the place, and the things say themselves what they can do.

    hover   the things at the place give the stretches to underline, the mouse cursor and the gestures they take; the editor
            marks the stretches and, while the mouse stays on them, keeps the gestures for the things (an Alt+click, a
            Ctrl+Shift+click and the column gestures stay the editor's own: they make carets, no thing can take them)
    rest    the mouse stays on a word: after a moment the things give their short toast (``hover``: the declaration and the
            first sentence of its doc comment), after a longer one the whole (``dwell``: the whole comment and the way on to
            the types it names). The host shows them; moving to another word, leaving the text and a click take them away
    click   the things at the place answer the gesture (``ctrl_click``, ``middle_click`` ...) with a reaction: ``Go`` opens a
            place, ``Copy`` copies, ``Do`` runs something, a ``Toast`` is said in the status line

The module knows no toolkit: the frame is the ``Host`` that opens, copies and says. It is polled (``poll``) by a timer of the
frame, because the editors queue what the mouse does and the frame takes it (there is no callback from Lua to Python).
"""

from __future__ import annotations

import time
from typing import Any, Callable, List, Optional, Sequence, Tuple

try:  # typing.Protocol is there from Python 3.8
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

from ..kit.interact import VERB_CLICK, Copy, Do, Go, Place, Pointer, Reaction, Surface, Toast, Touch
from .howl import PointerEvent

HOVER_DELAY = 0.5   # seconds the mouse rests on a word before the short toast shows
DWELL_DELAY = 1.4   # seconds before the whole one does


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

    def show_toasts(self, place: Place, toasts: Sequence[Toast]) -> None:
        """Shows the toasts of the things at the place next to the mouse (the more serious first). Optional: a host without it
        shows none."""

    def hide_toasts(self, grace: bool = False) -> None:
        """Takes the toasts away. With ``grace`` the mouse only left the text: it may be on its way into a toast, which then
        stays. Optional, as ``show_toasts``."""

    def toast_has_pointer(self) -> bool:
        """Whether the mouse is on a toast now. The text that a toast covers still says the mouse is on a word of it (when the
        toast changes under the mouse, for one), and the host's toasts are not to be answered with the toast of that word.
        Optional: a host without it has toasts that cannot be under the mouse."""


class Pointers:
    """The mouse of the Howl editors and the things under it."""

    def __init__(self, editors: Any, surface: Surface, host: Host, clock: Callable[[], float] = time.monotonic,
                 hover_delay: float = HOVER_DELAY, dwell_delay: float = DWELL_DELAY,
                 toasts_wanted: Callable[[], bool] = lambda: True) -> None:
        self.editors = editors
        self.surface = surface
        self.host = host
        self.clock = clock
        self.hover_delay = hover_delay
        self.dwell_delay = dwell_delay
        self.toasts_wanted = toasts_wanted  # whether toasts are shown at all (a setting of the user)
        self.touch: Optional[Touch] = None  # what is under the mouse now; None when it is off the text
        self.place: Optional[Place] = None  # where the mouse rests; None when it is off the text
        self._spot: Tuple = ()              # the word (or the character) the mouse rests on
        self._rested_since = 0.0            # when it came to that spot
        self._shown = 0                     # what the toasts of the spot are: 0 none yet, 1 the short ones, 2 the whole ones
        self._dismissed = False             # a click took them away: the spot has none until the mouse moves on

    # ---------------------------------------------------------------------------------------------- what comes in

    def poll(self) -> int:
        """Takes what the mouse did in the editors of the host since the last call and answers it. The number of events."""
        paths = getattr(self.host, "editor_paths", None)
        events = self.editors.take_pointer(paths() if paths is not None else None)
        for event in events:
            self.handle(event)
        self.tick()
        return len(events)

    def handle(self, event: PointerEvent) -> Optional[Reaction]:
        """One thing the mouse did: where it rests (it answers with the marks), that it left, or a click (the reaction that
        was performed, None when nothing reacted)."""
        if event.kind == "leave":
            self.touch = self.place = None
            self._spot = ()
            self._leave()
            return None
        if event.kind == "hover":
            if not self._over_toast():  # else the editor under a toast says the mouse came to a word that the toast covers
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
        self._rest_at(place)
        marks = touch.marks()
        if marks:
            verbs = [verb for verb in touch.verbs() if VERB_CLICK.match(verb)]
            self.editors.pointer_marks(place.path, marks, touch.cursor(), verbs)
        return touch

    # ---------------------------------------------------------------------------------------------------- toasts

    def _rest_at(self, place: Place) -> None:
        """The mouse is at a place: on the same word as before it keeps resting there, on another one the toasts of the old one go
        (after a moment of grace, as when it leaves the text: on its way down into a toast the mouse crosses the words below the
        one it came from) and the time starts again."""
        spot = (place.path, place.line, place.word_start, place.word_end) if place.word else (place.path, place.line, place.column)
        if spot == self._spot:
            return
        self._spot = spot
        self._rested_since = self.clock()
        self._dismissed = False
        if self._shown:
            self._shown = 0
            self._hide(True)

    def tick(self) -> None:
        """Called often (by ``poll``): the mouse has rested long enough on a word, and the things there give their toasts."""
        if self.touch is None or self._dismissed or self._shown >= 2 or not self._spot or not self.toasts_wanted():
            return
        waited = self.clock() - self._rested_since
        if self._shown == 0 and waited >= self.hover_delay:
            self._show(1, self.touch.hover())
        if self._shown == 1 and waited >= self.dwell_delay:
            self._show(2, self.touch.dwell())

    def _show(self, level: int, toasts: List[Toast]) -> None:
        self._shown = level
        show = getattr(self.host, "show_toasts", None)
        if toasts and show is not None and self.touch is not None:
            show(self.touch.place, toasts)

    def _over_toast(self) -> bool:
        over = getattr(self.host, "toast_has_pointer", None)
        return bool(over is not None and over())

    def _hide(self, grace: bool = False) -> None:
        hide = getattr(self.host, "hide_toasts", None)
        if hide is not None:
            hide(grace)

    def _leave(self) -> None:
        """The mouse left the text: toasts stay for a moment, since it may be on its way into one."""
        self._shown = 0
        self._hide(True)

    def dismiss(self) -> None:
        """The editor was clicked, with or without a gesture that the things took: no toasts on this spot until the mouse moves
        on."""
        self._dismiss()

    def _dismiss(self) -> None:
        """A click: the toasts of this spot are not wanted."""
        self._dismissed = True
        if self._shown:
            self._shown = 0
        self._hide()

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
        self._dismiss()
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
