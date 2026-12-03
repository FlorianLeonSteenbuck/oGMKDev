"""The syntax colours of the Howl editor, computed by the Python tokenizers.

The editor asks for the colours of a file in its mode. :mod:`ogmkdev.highlight` gives the coloured spans of a text; this
module turns them into the spans of Howl: byte offsets of the UTF-8 text, start 1-based and stop exclusive, in the
style names of Howl's theme. :class:`SyntaxService` computes them in a thread of its own, as the other background
services do.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, List, Optional, Tuple

from . import highlight
from .service import Cancelled, Service

# the Howl mode of a file and the language of its tokenizer; a mode that is not here keeps its own lexer
MODE_LANGUAGES = {
    "php": "php",
    "javascript": "ecmascript",
    "typescript": "typescript",
    "python": "python",
    "baredown": "baredown",
}

# the names of the styles of highlight.py that Howl's theme (ogmkdev/frame/theme.py, HOWL_STYLES) has under another name
HOWL_STYLES = {"regexp": "regex", "attribute": "member", "engine": "type"}

# the styles that are not coloured: the theme has no colour for an error token
UNCOLOURED = frozenset({"error"})

# (start, stop, style): start 1-based, stop after the last byte, the offsets of the Howl buffer
Span = Tuple[int, int, str]


def language_for(mode: str, path: str) -> Optional[str]:
    """The tokenizer language of a file in the Howl mode, or None when the mode has no tokenizer here."""
    language = MODE_LANGUAGES.get(mode)
    if language == "ecmascript" and path.lower().endswith(".jsx"):
        return "jsx"
    if language == "typescript" and path.lower().endswith(".tsx"):
        return "tsx"
    return language


def _byte_offsets(source: str) -> Callable[[int], int]:
    """The byte offset of each character index of source, the index after the last character included."""
    if source.isascii():
        return lambda index: index
    table = [0] * (len(source) + 1)
    total = 0
    for index, char in enumerate(source):
        table[index] = total
        total += len(char.encode("utf-8", "surrogatepass"))
    table[len(source)] = total
    return table.__getitem__


def howl_spans(language: str, source: str, dialect: Optional[str] = None) -> List[Span]:
    """The coloured spans of source for the Howl buffer: in order, not overlapping, with the styles of Howl's theme."""
    offset = _byte_offsets(source)
    found: List[Span] = []
    last_end = 0  # the character index after the span before
    for style, start, end in sorted(highlight.spans(language, source, dialect), key=lambda item: item[1]):
        if style in UNCOLOURED or end <= start or start < last_end:
            continue
        last_end = end
        found.append((offset(start) + 1, offset(end) + 1, HOWL_STYLES.get(style, style)))
    return found


class SyntaxService(Service):
    """Computes the syntax colours of a text in a thread of its own. The result is a dict with the path, the mode and the
    spans; a job that is cancelled delivers nothing. The latest request is the one that runs next."""

    label = "Syntax"

    def run(self, cancel: threading.Event, path: str, mode: str, language: str, source: str) -> Any:
        if cancel.is_set():
            raise Cancelled()
        found = howl_spans(language, source)
        if cancel.is_set():
            raise Cancelled()
        return {"path": path, "mode": mode, "spans": found}
