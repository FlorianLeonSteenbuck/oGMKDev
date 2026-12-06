"""The syntax colours of the Howl editor, computed by the Python tokenizers.

The editor asks for the colours of a file in its mode. :mod:`ogmkdev.highlight` gives the coloured spans of a text; this
module turns them into the spans of Howl: byte offsets of the UTF-8 text, start 1-based and stop exclusive, in the
style names of Howl's theme. :class:`SyntaxService` computes them in a thread of its own, as the other background
services do.

A part of the text that is written in another language (the text of a heredoc named ``<<<SQL``, see
:mod:`ogmkdev.injection`) is not coloured here: it is a span of its own with the style ``@<mode>`` (``@sql``), and Howl takes
it as a text of that mode and colours it with the lexer of the mode (howl/lib/howl/syntax_spans.moon). The stretches of
the part that are PHP (``$name``, ``{$expression}``) follow it as ordinary spans, inside the range of the part: they are the
only spans that overlap another one.
"""

from __future__ import annotations

import heapq
import os
import threading
from typing import Any, Callable, List, Optional, Tuple

from . import highlight, injection
from .lexers import modes
from .service import Cancelled, Service

# the Howl mode of a file and the language of its tokenizer: the howl-* ports colour as Howl's lexers do; a mode that is not
# here keeps its own lexer
MODE_LANGUAGES = {
    "php": "howl-php",
    "javascript": "howl-javascript",
    "typescript": "howl-typescript",
    "python": "howl-python",
    "html": "html",
    "baredown": "baredown",
    "markdown": "markdown",
    "coffeescript": "coffeescript",
    "litcoffeescript": "litcoffeescript",
    "cython": "cython",
    "erb": "erb",
    "haml": "haml",
    "jade": "jade",
    "jinja2": "jinja2",
    "css": "css",
    "gherkin": "cucumber",
    "mail-mode": "mail",
    "lisp": "lisp",
    "yaml": "yaml",
    "c": "c",
    "go": "go",
    "rust": "rust",
    "zig": "zig",
    "lua": "lua",
    "moonscript": "moonscript",
    "terraform": "terraform",
    "dart": "dart",
    "nim": "nim",
    "pascal": "pascal",
    "ruby": "ruby",
}

# the names of the styles of highlight.py that Howl's theme (ogmkdev/frame/theme.py, HOWL_STYLES) has under another name
HOWL_STYLES = {"regexp": "regex", "attribute": "member", "engine": "type", "code-inline": "code"}

# the styles that are not coloured: the theme has no colour for an error token
UNCOLOURED = frozenset({"error"})

# the style of a span that is a part in another language: this, and the Howl mode of the language
PART_STYLE = "@"

# (start, stop, style): start 1-based, stop after the last byte, the offsets of the Howl buffer
Span = Tuple[int, int, str]


def language_for(mode: str, path: str) -> Optional[str]:
    """The tokenizer language of a file in the Howl mode, or None when the mode has no tokenizer here."""
    language = MODE_LANGUAGES.get(mode)
    if language == "howl-javascript" and path.lower().endswith(".jsx"):
        return "jsx"
    if language == "howl-typescript" and path.lower().endswith(".tsx"):
        return "tsx"
    return language


def dialect_for(mode: str, path: str) -> Optional[str]:
    """The base mode of a template (erb, jinja2, etlua), named by the file name: html when the name names none. None for
    the other modes, which have no base."""
    return modes.base_for(mode, os.path.basename(path))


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


def _painted(found: List[Tuple[str, int, int]]) -> List[Tuple[str, int, int]]:
    """The spans without overlap: where spans overlap, the one that comes later in the list is shown."""
    points = sorted({point for _, start, end in found if end > start for point in (start, end)})
    by_start = sorted((index for index, (_, start, end) in enumerate(found) if end > start),
                      key=lambda index: found[index][1])
    painted: List[Tuple[str, int, int]] = []
    open_spans: List[Tuple[int, int]] = []  # (-index, end): the latest span that is still open is on top
    pointer = 0
    for position, following in zip(points, points[1:]):
        while pointer < len(by_start) and found[by_start[pointer]][1] <= position:
            index = by_start[pointer]
            heapq.heappush(open_spans, (-index, found[index][2]))
            pointer += 1
        while open_spans and open_spans[0][1] <= position:
            heapq.heappop(open_spans)
        if not open_spans:
            continue
        style = found[-open_spans[0][0]][0]
        if painted and painted[-1][0] == style and painted[-1][2] == position:
            painted[-1] = (style, painted[-1][1], following)
        else:
            painted.append((style, position, following))
    return painted


def _outside(spans: List[Span], parts: List[Tuple[int, int, List[Tuple[int, int]]]]) -> List[Span]:
    """The spans cut to what belongs to the language of the file: what is outside the parts, and the holes in them. The parts
    are (start, stop, holes) in the offsets of the spans, in order."""
    visible: List[Tuple[int, int]] = []
    position = 0
    for first, last, holes in parts:
        visible.append((position, first))
        visible.extend(holes)
        position = last
    visible.append((position, 1 << 62))
    kept: List[Span] = []
    cursor = 0
    for start, stop, style in spans:
        while cursor < len(visible) and visible[cursor][1] <= start:
            cursor += 1
        probe = cursor
        while probe < len(visible) and visible[probe][0] < stop:
            low, high = max(start, visible[probe][0]), min(stop, visible[probe][1])
            if high > low:
                kept.append((low, high, style))
            probe += 1
    return kept


def howl_spans(language: str, source: str, dialect: Optional[str] = None, mode: Optional[str] = None) -> List[Span]:
    """The coloured spans of source for the Howl buffer: in order, not overlapping, with the styles of Howl's theme.

    With the ``mode`` of the file the parts of the text that are written in another language are found (see the module
    doc): each is a span of the style ``@<mode of the language>`` that is left to Howl, the colours of the host are cut away
    from it, and the stretches of it that are the host's own follow it as spans inside its range."""
    offset = _byte_offsets(source)
    found = [(style, start, end) for style, start, end in highlight.spans(language, source, dialect)
             if style not in UNCOLOURED]
    spans = [(offset(start) + 1, offset(end) + 1, HOWL_STYLES.get(style, style)) for style, start, end in _painted(found)]
    parts = injection.regions(source, mode) if mode else []
    if not parts:
        return spans
    spans = _outside(spans, [(offset(part.start) + 1, offset(part.end) + 1,
                              [(offset(first) + 1, offset(last) + 1) for first, last in part.holes]) for part in parts])
    spans.extend((offset(part.start) + 1, offset(part.end) + 1, PART_STYLE + part.mode) for part in parts)
    spans.sort(key=lambda span: (span[0], not span[2].startswith(PART_STYLE)))  # a part before the holes that start with it
    return spans


class SyntaxService(Service):
    """Computes the syntax colours of a text in a thread of its own. The result is a dict with the path, the mode and the
    spans; a job that is cancelled delivers nothing. The latest request is the one that runs next."""

    label = "Syntax"

    def run(self, cancel: threading.Event, path: str, mode: str, language: str, source: str) -> Any:
        if cancel.is_set():
            raise Cancelled()
        found = howl_spans(language, source, dialect_for(mode, path), mode)
        if cancel.is_set():
            raise Cancelled()
        return {"path": path, "mode": mode, "spans": found}
