"""Dialogs: a question to the user is plain data, and a backend asks it.

A part of the program that needs an answer describes the question (``Message``, ``Confirm``, ``Text``, ``Choice``,
``Folder``, ``File``) and hands it to ``Dialogs`` together with what to do with the answer. It does not open a window: a
backend does, and a window system answers late, so the answer comes to a function that was given with the question
(``done``). The answer is ``None`` when the user cancelled.

``Scripted`` is a backend that answers from a list, at once: tests and automation use it, and it keeps the questions it
was asked.

The kit has no GTK. ``ogmkdev.manage.dialogs`` has the backend that shows GTK dialogs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Protocol, Sequence, Tuple, Union

from . import Failure

Answer = Callable[[Any], None]
LEVELS = ("info", "warning", "error")


@dataclass(frozen=True)
class Message:
    title: str
    text: str
    level: str = "info"


@dataclass(frozen=True)
class Confirm:
    title: str
    text: str
    yes: str = "OK"
    no: str = "Cancel"


@dataclass(frozen=True)
class Text:
    title: str
    label: str
    default: str = ""
    # an answer the user types is checked: the text of a problem, or None when it is fine
    validate: Optional[Callable[[str], Optional[str]]] = None
    # a line without a letter in it is an answer too, where the question says what an empty answer means; else it is none
    empty: bool = False


@dataclass(frozen=True)
class Choice:
    title: str
    label: str
    options: Tuple[str, ...]
    default: int = 0


@dataclass(frozen=True)
class Folder:
    title: str
    accept: str = "Open"
    start: str = ""


@dataclass(frozen=True)
class File:
    title: str
    accept: str = "Open"
    save: bool = False
    start: str = ""
    name: str = ""             # the file name suggested when saving


Request = Union[Message, Confirm, Text, Choice, Folder, File]


class Backend(Protocol):
    """Whatever shows a question and gives the answer to ``answer``: a string for Text, Choice (the option), Folder and
    File (the path), True for Confirm and Message, None for a cancel."""

    def show(self, request: Request, answer: Answer) -> None: ...


class Dialogs:
    """The questions the program asks, in one place."""

    def __init__(self, backend: Backend) -> None:
        self.backend = backend
        self.asked: List[Request] = []  # the questions that were asked, the latest last (kept to 50)

    def ask(self, request: Request, done: Answer) -> None:
        self.asked.append(request)
        del self.asked[:-50]
        self.backend.show(request, done)

    def message(self, title: str, text: str, level: str = "info", done: Optional[Answer] = None) -> None:
        self.ask(Message(title, text, level if level in LEVELS else "info"), done or (lambda _answer: None))

    def confirm(self, title: str, text: str, on_yes: Callable[[], None], on_no: Optional[Callable[[], None]] = None,
                yes: str = "OK", no: str = "Cancel") -> None:
        def answered(value: Any) -> None:
            if value:
                on_yes()
            elif on_no is not None:
                on_no()

        self.ask(Confirm(title, text, yes, no), answered)

    def text(self, title: str, label: str, on_ok: Callable[[str], None], default: str = "",
             validate: Optional[Callable[[str], Optional[str]]] = None, empty: bool = False) -> None:
        """Asks for a line of text; ``on_ok`` gets it without the blanks around it, unless the user cancelled or left it empty
        (an empty line is an answer where ``empty`` says so)."""
        def answered(value: Any) -> None:
            if isinstance(value, str) and (value.strip() or empty):
                on_ok(value.strip())

        self.ask(Text(title, label, default, validate, empty), answered)

    def choice(self, title: str, label: str, options: Sequence[str], on_choice: Callable[[str], None],
               default: int = 0) -> None:
        def answered(value: Any) -> None:
            if isinstance(value, str) and value in options:
                on_choice(value)

        self.ask(Choice(title, label, tuple(options), default), answered)

    def folder(self, title: str, on_chosen: Callable[[str], None], accept: str = "Open", start: str = "") -> None:
        def answered(value: Any) -> None:
            if isinstance(value, str) and value:
                on_chosen(value)

        self.ask(Folder(title, accept, start), answered)

    def file(self, title: str, on_chosen: Callable[[str], None], accept: str = "Open", save: bool = False,
             start: str = "", name: str = "") -> None:
        def answered(value: Any) -> None:
            if isinstance(value, str) and value:
                on_chosen(value)

        self.ask(File(title, accept, save, start, name), answered)


def check(request: Text, text: str) -> Optional[str]:
    """The problem the request's ``validate`` finds in a text, None when it is fine (or the request has no check)."""
    return request.validate(text) if request.validate is not None else None


class Scripted:
    """A backend with the answers ready: each question takes the next answer (None cancels; no answer left cancels)."""

    def __init__(self, *answers: Any) -> None:
        self.answers: List[Any] = list(answers)
        self.shown: List[Request] = []

    def feed(self, *answers: Any) -> None:
        self.answers.extend(answers)

    def show(self, request: Request, answer: Answer) -> None:
        self.shown.append(request)
        value = self.answers.pop(0) if self.answers else None
        if isinstance(request, Text) and isinstance(value, str) and check(request, value) is not None:
            value = None  # an answer the check refuses is no answer
        answer(value)
