"""The dialogs facade: every question the program asks, and every dialog window it opens, in one place.

The questions are the plain data of ``ogmkdev.kit.dialogs`` (a message, a yes/no, a line of text, a choice, a folder, a file);
the backend (GTK dialogs in the frame, ``Scripted`` in tests) shows them. The facade ties them to the windows: a question that
is open is a modal window in the windows facade, so ``windows.modal()`` tells whether the user is being asked something (a
hover toast, for one, stays away while a dialog is open). The application's own dialog windows (the settings, the run
configurations) are tracked the same way with ``custom``.
"""

from __future__ import annotations

import itertools
from typing import Any, Callable, List, Optional, Sequence

from ..kit import Failure
from ..kit.dialogs import Answer, Backend, Dialogs as Questions, Request, Scripted
from ..kit.windows import Window
from .windows import Windows

TITLE_OF = {"Message": "title", "Confirm": "title", "Text": "title", "Choice": "title", "Folder": "title", "File": "title"}


class Tracked:
    """A backend that keeps the windows facade informed: a question is a modal window while it waits for the answer. It asks the
    backend of the facade it belongs to as that is when the question comes, so a backend that is put in later is the one that asks."""

    def __init__(self, owner: "Dialogs", windows: Windows) -> None:
        self.owner = owner
        self.windows = windows
        self._numbers = itertools.count(1)

    def show(self, request: Request, answer: Answer) -> None:
        name = f"question-{next(self._numbers)}"
        self.windows.adopt(Window(name, getattr(request, "title", ""), "dialog", modal=True))

        def answered(value: Any) -> None:
            self.windows.closed(name)
            answer(value)

        self.owner.backend.show(request, answered)


class Dialogs:
    def __init__(self, backend: Optional[Backend] = None, windows: Optional[Windows] = None) -> None:
        self.windows = windows or Windows()
        self.backend: Backend = backend or Scripted()  # whatever shows the questions; it may be replaced (a test scripts the answers)
        self.questions = Questions(Tracked(self, self.windows))
        self._custom = itertools.count(1)

    # the questions: the kit's own methods
    def message(self, title: str, text: str, level: str = "info", done: Optional[Answer] = None) -> None:
        self.questions.message(title, text, level, done)

    def confirm(self, title: str, text: str, on_yes: Callable[[], None], on_no: Optional[Callable[[], None]] = None,
                yes: str = "OK", no: str = "Cancel") -> None:
        self.questions.confirm(title, text, on_yes, on_no, yes, no)

    def text(self, title: str, label: str, on_ok: Callable[[str], None], default: str = "",
             validate: Optional[Callable[[str], Optional[str]]] = None, empty: bool = False) -> None:
        self.questions.text(title, label, on_ok, default, validate, empty)

    def choice(self, title: str, label: str, options: Sequence[str], on_choice: Callable[[str], None],
               default: int = 0) -> None:
        self.questions.choice(title, label, options, on_choice, default)

    def folder(self, title: str, on_chosen: Callable[[str], None], accept: str = "Open", start: str = "") -> None:
        self.questions.folder(title, on_chosen, accept, start)

    def file(self, title: str, on_chosen: Callable[[str], None], accept: str = "Open", save: bool = False,
             start: str = "", name: str = "") -> None:
        self.questions.file(title, on_chosen, accept, save, start, name)

    def custom(self, title: str, open_window: Callable[[Callable[[], None]], Any], modal: bool = False,
               name: Optional[str] = None) -> Optional[str]:
        """A dialog window of the application's own (settings, run configurations): ``open_window(closed)`` makes and
        shows it and returns it, and ``closed`` is what it calls when it closes (a window that the toolkit does not have any
        more is closed without it). The window is tracked as a dialog under ``name``, or under a number; its name, or None when
        ``open_window`` failed or the name is open already (``open_window`` is not called then)."""
        name = name or f"dialog-{next(self._custom)}"
        if isinstance(self.windows.adopt(Window(name, title, "dialog", modal=modal)), Failure):
            return None
        try:
            handle = open_window(lambda: self.windows.closed(name))
        except Exception:
            self.windows.closed(name)
            return None
        self.windows.attach(name, handle)
        return name

    @property
    def asked(self) -> List[Request]:
        return self.questions.asked
