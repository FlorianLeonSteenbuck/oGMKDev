"""The things in a text that the mouse can touch, as types of their own: a word the index knows (``Definition``) and a file
that the text names (``FileLink``).

They are the kind of thing ``ogmkdev.kit.interact`` is made for. A type says what the mouse can do with it by the methods it
has (``ctrl_click``, ``middle_click`` ...), and answers with what happens (``Go``, ``Do``, ``Toast``): there is no table of
handlers and nothing is listened to. The ``Surface`` of the application asks the providers of this module what is at a place
(``definitions_at``, ``file_links_at``), so the things are found again each time, from the current index and the current text.

A file can hold parts that are written in another language (the text of a PHP heredoc named SQL or HTML, see
``ogmkdev.injection``). The editor tells the language at the pointer (``Place.mode``), and the providers answer by that language:
in a part of markup the references to files and ids are those of a markup file, in a part of SQL, JavaScript or CSS the
declarations of that language are what the index is asked for, and the paths that a PHP file builds from ``__DIR__`` belong to
the PHP of the file only.

This module knows no toolkit. What a thing cannot answer with a plain reaction (a list of definitions, a pane beside the
editor, the clipboard) it asks of a ``Navigator``, which the frame is. What a word says while the mouse rests on it (its
declaration and the doc comment above it, the words of that comment that lead on) is made by ``documentation.py``, and shown by
``toasts.py``.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Iterable, List, Optional, Sequence

try:  # typing.Protocol is there from Python 3.8
    from typing import Protocol
except ImportError:  # pragma: no cover
    Protocol = object  # type: ignore

from .. import injection, languages, markup, php_paths
from ..index import PHP_EXTENSIONS
from ..kit.interact import Do, Go, Place, Pointer, Spanning, Toast
from .documentation import Documentation


class Navigator(Protocol):
    """What the things ask of the application when a plain reaction is not enough."""

    def show_definitions(self, word: str, symbols: Sequence[Any]) -> None:
        """Shows the declarations of a word as a list to choose from."""

    def open_place(self, path: str, line: int = 0, column: int = 0) -> None:
        """Opens a place in the pane in use."""

    def open_beside(self, path: str, line: int = 0, column: int = 0) -> None:
        """Opens a place in the pane next to the one in use."""

    def find_usages_of(self, name: str) -> None:
        """Lists where a name is used."""

    def copy_text(self, text: str) -> None:
        """Puts text on the clipboard."""


# ----------------------------------------------------------------------------------------------- a word of the index


class Definition(Spanning):
    """A word that the index knows declarations of (a class, a function, a method, an id). Ctrl+click goes to the declaration,
    or shows the list of them when there are several; a middle click opens the declaration beside the editor. The context menu
    of the word has both and the usages. While the mouse rests on it the word shows its declaration and the first sentence of
    its doc comment (``hover``), and when the mouse stays the whole comment, with a way on to the types it names (``dwell``)."""

    priority = 0

    def __init__(self, path: str, line: int, start: int, end: int, word: str, symbols: Sequence[Any],
                 navigator: Navigator, documentation: Optional[Documentation] = None) -> None:
        self.path, self.line, self.start, self.end = path, line, start, end
        self.word = word
        self.symbols = list(symbols)
        self._navigator = navigator
        self._documentation = documentation

    def hover(self, pointer_: Pointer):
        return self._documentation.short(self.word, self.symbols) if self._documentation is not None else None

    def dwell(self, pointer_: Pointer):
        return self._documentation.whole(self.word, self.symbols) if self._documentation is not None else None

    def ctrl_click(self, pointer_: Pointer):
        if len(self.symbols) == 1:
            symbol = self.symbols[0]
            return Go(symbol.file, symbol.line, symbol.column or 1)
        return Do(lambda: self._navigator.show_definitions(self.word, self.symbols),
                  f"{len(self.symbols)} definitions of {self.word}")

    def middle_click(self, pointer_: Pointer):
        if len(self.symbols) == 1:
            symbol = self.symbols[0]
            return Do(lambda: self._navigator.open_beside(symbol.file, symbol.line, symbol.column or 1),
                      f"open the definition of {self.word} beside")
        return self.ctrl_click(pointer_)  # a choice has to be made: the list

    def context_menu(self):
        symbols = self.symbols
        return [(f"Go to Definition of {self.word}", "pointer-go-definition", lambda: self._go(symbols)),
                (f"Open Definition of {self.word} Beside", "pointer-open-beside", lambda: self._beside(symbols)),
                (f"Find Usages of {self.word}", "pointer-find-usages", lambda: self._navigator.find_usages_of(self.word))]

    def _go(self, symbols: Sequence[Any]) -> None:
        if len(symbols) == 1:
            self._navigator.open_place(symbols[0].file, symbols[0].line, symbols[0].column or 1)
        else:
            self._navigator.show_definitions(self.word, symbols)

    def _beside(self, symbols: Sequence[Any]) -> None:
        symbol = symbols[0]
        self._navigator.open_beside(symbol.file, symbol.line, symbol.column or 1)


# ------------------------------------------------------------------------------------------------ a file the text names


class FileLink(Spanning):
    """A file that the text names: a path that a PHP file builds from ``__DIR__``, or the value of an ``href``, ``src``,
    ``url(...)`` or ``@import`` of a markup or style file. Ctrl+click opens the file, a middle click opens it beside the editor.
    A link whose file is not there is not underlined, and a click says so."""

    priority = 10

    def __init__(self, path: str, line: int, start: int, end: int, target: str, shown: str, navigator: Navigator) -> None:
        self.path, self.line, self.start, self.end = path, line, start, end
        self.target = target
        self.shown = shown
        self._navigator = navigator

    @property
    def exists(self) -> bool:
        return os.path.isfile(self.target)

    @property
    def underline(self) -> bool:  # type: ignore[override]
        return self.exists

    def _missing(self) -> Toast:
        return Toast("warning", "Not a file", f"{self.shown} is not a file next to this one")

    def ctrl_click(self, pointer_: Pointer):
        return Go(self.target) if self.exists else self._missing()

    def middle_click(self, pointer_: Pointer):
        if not self.exists:
            return self._missing()
        return Do(lambda: self._navigator.open_beside(self.target), f"open {os.path.basename(self.target)} beside")

    def context_menu(self):
        if not self.exists:
            return []
        return [(f"Open {os.path.basename(self.target)} Beside", "pointer-open-file-beside",
                 lambda: self._navigator.open_beside(self.target)),
                ("Copy Path", "pointer-copy-path", lambda: self._navigator.copy_text(self.target))]


# --------------------------------------------------------------------------------------------------------- providers


def _declared_in_mode(symbols: Sequence[Any], mode: str) -> List[Any]:
    """The symbols declared in files of the language of a Howl mode: what a place in a part of that language is asked for."""
    names = injection.MODE_LANGUAGES.get(mode, frozenset())
    return [symbol for symbol in symbols if languages.detect(symbol.file).language in names]


def definitions_at(index_of: Callable[[], Any], markup_enabled: Callable[..., bool],
                   navigator: Navigator) -> Callable[[Place], Iterable[Any]]:
    """The provider of the words that the index declares: ``index_of`` gives the index as it is now (None, or an index that is
    still empty, while it is being built), ``markup_enabled`` whether the ids and declarations of markup files are definitions
    in a file (they are not in a PHP file; it is given the Howl mode of the part for a place in a part in another language).
    The question is only asked when the word has declarations. A place in a part of the file that is written in another
    language is asked for the declarations of that language only."""

    def lookup(name: str) -> List[Any]:
        index = index_of()
        return index.definitions(name) if index is not None else []

    documentation = Documentation(lookup, navigator)

    def provide(place: Place) -> List[Definition]:
        if not place.word:
            return []
        index = index_of()
        if index is None:
            return []
        found = index.definitions(place.word)
        if not found:
            return []
        if place.embedded:
            found = _declared_in_mode(found, place.mode)
            enabled = (lambda: markup_enabled(place.path, place.mode))
        else:
            enabled = (lambda: markup_enabled(place.path))
        if any(symbol.kind in ("id", "declaration") for symbol in found) and not enabled():
            found = [symbol for symbol in found if symbol.kind not in ("id", "declaration")]
        if not found:
            return []
        return [Definition(place.path, place.line, place.word_start, place.word_end, place.word, found, navigator,
                           documentation)]

    return provide


def file_links_at(markup_enabled: Callable[..., bool], navigator: Navigator,
                  base_of: Optional[Callable[[str], str]] = None) -> Callable[[Place], Iterable[Any]]:
    """The provider of the files that the text names. In a PHP file that is a path built from ``__DIR__`` (the file next to the
    PHP file), in a markup or style file the value of a reference (where ``markup_enabled`` says so), found next to the file that
    holds it. References that are no files (``#id``, ``http://...``, ``mailto:``) are not links to a file. A place in a part of
    the file in another language is asked as that language is: the paths of the PHP are not looked for there, and the
    references are those of a part of markup (HTML, XML, CSS) only."""
    base = base_of or os.path.dirname

    def provide(place: Place) -> List[FileLink]:
        if not place.text or not place.path or place.column < 1:
            return []
        if place.embedded and place.mode not in injection.MARKUP_MODES:
            return []
        here = base(place.path)
        if not place.embedded and os.path.splitext(place.path)[1].lower() in PHP_EXTENSIONS:
            found = php_paths.path_span_at(place.text, place.column, here)
            if found is not None:
                target, start, end = found
                return [FileLink(place.path, place.line, start, end, target, target, navigator)]
        span = markup.reference_span_at(place.text, place.column)
        if span is None:
            return []
        value, start, end = span
        if not value or value.startswith("#") or "://" in value or value.startswith("mailto:"):
            return []
        if not (markup_enabled(place.path, place.mode) if place.embedded else markup_enabled(place.path)):
            return []
        name = value.split("#", 1)[0].split("?", 1)[0]
        if not name:
            return []
        return [FileLink(place.path, place.line, start, end, os.path.normpath(os.path.join(here, name)), value, navigator)]

    return provide
