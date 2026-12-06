"""Interact: hover and clicks on the things in the editor, asked of the things themselves.

The usual way is a list of listeners: someone registers "when the pointer rests here, call me", and an event bus calls them.
This kit works the other way round. The things in the editor (a diagnostic, a symbol, a link, a placeholder of a template, a
word in a doc comment) are objects of their own types, and a type says what it can do by having methods with these names:

=================  =====================================================================================
``hover``          the pointer is on it: gives a ``Toast`` (an error, a hint, a short doc) or None
``dwell``          the pointer stayed on it for a while: a bigger ``Toast`` (the full docs, a template box)
``click``          a plain click; the modified ones are ``ctrl_click``, ``alt_click``, ``shift_click``,
                   ``ctrl_alt_click`` ..., ``middle_click`` and ``double_click``
``context_menu``   the entries it adds to the context menu (items or (label, action) tuples)
``cursor``         the name of the mouse cursor over it (``pointer``, ``help``, ``text``)
``covers``         whether it is at a place (a thing that is found through a provider needs it)
=================  =====================================================================================

Every method is optional and takes the ``Pointer`` that touched it. Which methods a thing has is read from the thing when it is
asked (``verbs_of``): what a type gets or loses is what the editor can do with it, and nothing was registered anywhere.

The host (the frame) asks a ``Surface`` what is at a place. The surface asks its providers, plain functions that return
the things at a place, so the things are pulled out of the model when they are wanted, never stored in a table of handlers.
``Surface.touch(place)`` gives a ``Touch``, which asks every thing there and combines the answers.

A ``Toast`` is a small box of the kinds ``error``, ``warning``, ``hint``, ``info``, ``doc`` and ``template`` (a big box with
the whole template). Its ``Link``s lead on to other things, and a ``Trail`` walks through them and back (click through
the docs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

TOAST_KINDS = ("error", "warning", "hint", "info", "doc", "template")
MODIFIERS = ("ctrl", "alt", "shift", "super")  # in the order they are written in a verb: ctrl_alt_click
VERB_CLICK = re.compile(r"^(?:(?:ctrl|alt|shift|super)_)*(?:double_|middle_|right_)?click$")
PLAIN = ("hover", "dwell", "context_menu", "cursor", "covers")


# ---------------------------------------------------------------------------------------------------- places


@dataclass(frozen=True)
class Place:
    """Where the pointer is: a file, a line and a column (1-based), and where on the screen (to anchor a toast). A host that
    knows the text there also gives the ``word`` under the pointer with the columns it stretches over (``word_start``, and
    ``word_end`` which is the column after the last, both 0 without a word) and the ``text`` of the line, so that what is asked
    for a place need not read the file again. It also gives the language there: the ``mode`` of the text at the place and the
    ``host`` mode of the file, which differ where a part of the file is written in another language (the text of a PHP
    heredoc named SQL): what a touch means is decided by the language at the place."""

    path: str = ""
    line: int = 0
    column: int = 0
    x: float = 0.0
    y: float = 0.0
    word: str = ""
    word_start: int = 0
    word_end: int = 0
    text: str = ""
    mode: str = ""
    host: str = ""

    @property
    def embedded(self) -> bool:
        """Whether the place is in a part of the file that is written in another language than the file."""
        return bool(self.mode) and bool(self.host) and self.mode != self.host

    @property
    def language_mode(self) -> str:
        """The mode of the language at the place: the mode of the part there, else the mode of the file ("" when the host does
        not tell)."""
        return self.mode or self.host


@dataclass(frozen=True)
class Pointer:
    """A touch at a place: which button, how many presses, and which modifier keys were held."""

    place: Place = Place()
    modifiers: FrozenSet[str] = frozenset()
    button: int = 1
    presses: int = 1

    def verb(self) -> str:
        """The name of the method that answers this gesture: ``click``, ``ctrl_click``, ``middle_click``,
        ``ctrl_alt_double_click`` ..."""
        held = "".join(f"{name}_" for name in MODIFIERS if name in self.modifiers)
        kind = {2: "middle_", 3: "right_"}.get(self.button, "")
        if self.button == 1 and self.presses == 2:
            kind = "double_"
        return f"{held}{kind}click"


def pointer(place: Place, *modifiers: str, button: int = 1, presses: int = 1) -> Pointer:
    """A pointer: ``pointer(place, "ctrl")`` is a Ctrl+click."""
    return Pointer(place, frozenset(modifiers), button, presses)


# ----------------------------------------------------------------------------------------------- the answers


@dataclass(frozen=True)
class Action:
    """Something a toast offers to do: a label and what it runs."""

    label: str
    run: Callable[[], Any]


@dataclass(frozen=True)
class Link:
    """A word or a button in a toast that leads on. ``to`` is another toast, a thing (its ``dwell`` or ``hover`` gives
    the next toast), or a function that gives the next toast when it is followed; ``target`` is a place the link leaves
    the toast for (a ``path:line`` or an address) when there is no next toast."""

    label: str
    to: Any = None
    target: str = ""


@dataclass(frozen=True)
class Field:
    """A place in a template that is filled in: its name, what it holds first, and where it sits in the text."""

    name: str
    default: str = ""
    start: int = 0
    stop: int = 0


@dataclass(frozen=True)
class Ref:
    """A word in the text of a toast that leads on, as a link does (the ``@see Cart`` of a doc comment): where it sits in the
    ``body`` (characters from ``start`` up to ``stop``) and the link that clicking it follows."""

    start: int
    stop: int
    link: Link


@dataclass(frozen=True)
class Toast:
    """A box of information for the thing under the pointer."""

    kind: str = "info"
    title: str = ""
    body: str = ""
    links: Tuple[Link, ...] = ()
    actions: Tuple[Action, ...] = ()
    fields: Tuple[Field, ...] = ()                 # the places of a template
    mark: Optional[Tuple[int, int, int, int]] = None  # the range in the editor to highlight: line, column, end line, end column
    big: bool = False                              # a box of its own size (the template box), not a small tip
    priority: int = 0                              # the higher comes first when several things answer
    refs: Tuple[Ref, ...] = ()                     # the words of the body that lead on
    language: str = ""                             # the language it speaks of (its key in ogmkdev.langcolors): its stripe is the language's

    @property
    def severity(self) -> int:
        """How serious: error 3, warning 2, hint 1, anything else 0 (to sort a stack of toasts)."""
        return {"error": 3, "warning": 2, "hint": 1}.get(self.kind, 0)


@dataclass(frozen=True)
class Go:
    """A click that opens a place."""

    path: str
    line: int = 0
    column: int = 0


@dataclass(frozen=True)
class Copy:
    """A click that puts text on the clipboard."""

    text: str


@dataclass(frozen=True)
class Do:
    """A click that runs something."""

    run: Callable[[], Any]
    label: str = ""


Reaction = Union[Go, Copy, Do, Toast, bool, None]


def toast(kind: str, title: str = "", body: str = "", **more: Any) -> Toast:
    """A toast, checked: the kind must be one of TOAST_KINDS."""
    if kind not in TOAST_KINDS:
        raise ValueError(f"kind is one of {TOAST_KINDS}, not {kind!r}")
    return Toast(kind, title, body, **more)


# ------------------------------------------------------------------------------------------------ the things


def verbs_of(thing: Any) -> FrozenSet[str]:
    """What a thing can do, read from the thing: the names of its methods that are verbs (``hover``, ``ctrl_click`` ...)."""
    found = set()
    for name in dir(type(thing)):
        if name.startswith("_"):
            continue
        if (name in PLAIN or VERB_CLICK.match(name)) and callable(getattr(thing, name, None)):
            found.add(name)
    return frozenset(found)


def can(thing: Any, verb: str) -> bool:
    return verb in verbs_of(thing)


class Spanning:
    """A base for things that sit on a stretch of one line: ``covers`` follows from ``line``, ``start`` and ``end`` (columns,
    1-based, the end not included; an ``end`` of 0 is the rest of the line). A type that spans lines writes its own ``covers``.
    A thing that can be clicked is underlined while the pointer is on it, unless it sets ``underline`` to False."""

    path: str = ""
    line: int = 0
    start: int = 0
    end: int = 0
    priority: int = 0
    underline: bool = True

    def covers(self, place: Place) -> bool:
        if self.path and place.path and self.path != place.path:
            return False
        if place.line != self.line:
            return False
        return place.column >= self.start and (self.end == 0 or place.column < self.end)


def _priority(thing: Any) -> int:
    value = getattr(thing, "priority", 0)
    return value if isinstance(value, int) else 0


# ---------------------------------------------------------------------------------------------- the surface

Provider = Callable[[Place], Iterable[Any]]


class Surface:
    """What is at a place: the things the providers find there. A provider is a function that returns the things at a place,
    such as the diagnostics of a file or the symbols at a position; it is asked every time, so the answer is always the
    current state of the model."""

    def __init__(self) -> None:
        self._providers: Dict[str, Provider] = {}

    def provide(self, name: str, provider: Provider) -> None:
        """Adds a provider, or replaces the one of that name."""
        self._providers[name] = provider

    def withdraw(self, name: str) -> bool:
        return self._providers.pop(name, None) is not None

    def names(self) -> List[str]:
        return list(self._providers)

    def things(self, place: Place) -> List[Any]:
        """The things at the place, the one with the higher ``priority`` first, otherwise in the order of the providers. A
        provider that fails gives none."""
        found: List[Any] = []
        for provider in self._providers.values():
            try:
                found += [thing for thing in provider(place) if thing is not None]
            except Exception:
                continue
        return sorted(found, key=lambda thing: -_priority(thing))

    def touch(self, place: Place) -> "Touch":
        return Touch(place, self.things(place))


class Touch:
    """The things at one place, asked together."""

    def __init__(self, place: Place, things: Sequence[Any]) -> None:
        self.place = place
        self.things = list(things)

    def verbs(self) -> FrozenSet[str]:
        """Everything that can be done at the place: the verbs of all the things there."""
        found: set = set()
        for thing in self.things:
            found |= verbs_of(thing)
        return frozenset(found)

    def _ask(self, verb: str, *arguments: Any) -> Iterator[Any]:
        for thing in self.things:
            method = getattr(thing, verb, None)
            if callable(method) and verb in verbs_of(thing):
                try:
                    yield method(*arguments)
                except Exception:  # a thing that fails at its answer does not break the others
                    continue

    def hover(self, pointer_: Optional[Pointer] = None) -> List[Toast]:
        """The toasts of the things the pointer rests on: the more serious first, then by priority."""
        pointer_ = pointer_ or Pointer(self.place)
        return _stack(self._ask("hover", pointer_))

    def dwell(self, pointer_: Optional[Pointer] = None) -> List[Toast]:
        """The toasts of the things the pointer stayed on for a while."""
        pointer_ = pointer_ or Pointer(self.place)
        return _stack(self._ask("dwell", pointer_))

    def click(self, pointer_: Pointer) -> Reaction:
        """The reaction of the first thing that answers the gesture (``click``, ``ctrl_click`` ...) with something other
        than None or False; None when nothing reacts."""
        for answer in self._ask(pointer_.verb(), pointer_):
            if answer is not None and answer is not False:
                return answer
        return None

    def menu(self) -> List[Any]:
        """The things at the place, for ``Contexts.build``: each may bring entries of its own."""
        return [thing for thing in self.things if "context_menu" in verbs_of(thing)]

    def clickable(self) -> bool:
        """Whether a click of any kind does something at the place."""
        return any(VERB_CLICK.match(verb) for verb in self.verbs())

    def marks(self) -> List[Tuple[int, int, int]]:
        """The stretches to underline while the pointer is on the place: (line, first column, column after the last) of
        every thing there that can be clicked and says where it sits (``line``, ``start`` and ``end``, as ``Spanning``
        has them; an ``end`` of 0 is not a stretch and is left out). A thing whose ``underline`` is False (a link whose target
        is not there) can be clicked, but is not marked as if it led somewhere."""
        found: List[Tuple[int, int, int]] = []
        for thing in self.things:
            if not any(VERB_CLICK.match(verb) for verb in verbs_of(thing)):
                continue
            if getattr(thing, "underline", True) is False:
                continue
            line, start, end = (getattr(thing, name, 0) for name in ("line", "start", "end"))
            if all(isinstance(value, int) for value in (line, start, end)) and line > 0 and start > 0 and end > start:
                if (line, start, end) not in found:
                    found.append((line, start, end))
        return found

    def cursor(self) -> str:
        """The mouse cursor for the place: what the first thing names, ``pointer`` when something can be clicked, else
        ``text``."""
        for name in self._ask("cursor", Pointer(self.place)):
            if isinstance(name, str) and name:
                return name
        return "pointer" if self.clickable() else "text"


def _stack(answers: Iterable[Any]) -> List[Toast]:
    toasts = [answer for answer in answers if isinstance(answer, Toast)]
    return sorted(toasts, key=lambda item: (-item.severity, -item.priority))


# ------------------------------------------------------------------------------------------------- the trail


class Trail:
    """Clicking through toasts: the first toast, the ones its links lead to, and the way back."""

    def __init__(self, first: Toast) -> None:
        self._steps: List[Toast] = [first]
        self._at = 0

    @property
    def current(self) -> Toast:
        return self._steps[self._at]

    @property
    def can_back(self) -> bool:
        return self._at > 0

    @property
    def can_forward(self) -> bool:
        return self._at < len(self._steps) - 1

    def history(self) -> List[Toast]:
        return list(self._steps)

    def follow(self, link: Link) -> Optional[Toast]:
        """Goes through a link of the current toast. Its ``to`` gives the next toast: itself when it is a toast, the
        ``dwell`` (else the ``hover``) of a thing, or the answer of a function. The new toast becomes the current one and the
        steps after the old one are dropped. None, and nothing changes, when the link has no next toast."""
        following = _resolve(link.to)
        if following is None:
            return None
        del self._steps[self._at + 1:]
        self._steps.append(following)
        self._at += 1
        return following

    def back(self) -> Optional[Toast]:
        if not self.can_back:
            return None
        self._at -= 1
        return self.current

    def forward(self) -> Optional[Toast]:
        if not self.can_forward:
            return None
        self._at += 1
        return self.current


def _resolve(target: Any) -> Optional[Toast]:
    if isinstance(target, Toast):
        return target
    if target is None:
        return None
    candidate = target
    if callable(target) and not verbs_of(target):
        try:
            candidate = target()
        except Exception:
            return None
        if isinstance(candidate, Toast):
            return candidate
    for verb in ("dwell", "hover"):
        method = getattr(candidate, verb, None)
        if callable(method):
            try:
                answer = method(Pointer())
            except Exception:
                return None
            if isinstance(answer, Toast):
                return answer
    return None
