"""Languages inside languages: the parts of a text that are written in another language than the file.

The text of a PHP heredoc or nowdoc whose label names a language (``<<<SQL``, ``<<<HTML``, ``<<<JS``, ``<<<CSS``,
``<<<JSON``) is a text of that language. It has everything an editor gives a file of that language, and the editor keeps
the languages apart: Howl takes the part as an embedded mode (``buffer:mode_at``), so its colours, its completion, its
comment syntax and its auto pairs are those of the language at the cursor; the frame asks the language at the mouse what a
click means, and it sends the code templates, the diagnostics and the TODO words of each language for its part.

This module only finds the parts. It has no lexer, tokenizer, syntax tree or parser of its own: where a part is comes from
:mod:`ogmkdev.heredoc` (the scanner that follows PHP's rules for the closing label), the stretches of a part that are PHP
(``$name``, ``{$expression}``) from the rule of an interpolation of Howl's PHP lexer (:func:`interpolations`), and what a
part is coloured and checked with is whatever the program uses for a file of that language.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, List, Optional, Sequence, Tuple

from . import heredoc
from .lexers import howl_php_lexer

_BLANK = re.compile(r"[^\n]")

# the language that a label names: (Howl mode, the language of ogmkdev.languages, the SQL dialect or None)
Named = Tuple[str, str, Optional[str]]

_SQL = ("sql", "sql")
LABELS: Dict[str, Named] = {
    "sql": (*_SQL, None), "sqlite": (*_SQL, None), "mysql": (*_SQL, "mysql"), "mariadb": (*_SQL, "mariadb"),
    "mssql": (*_SQL, "mssql"), "tsql": (*_SQL, "mssql"), "pgsql": (*_SQL, "postgresql"),
    "postgres": (*_SQL, "postgresql"), "postgresql": (*_SQL, "postgresql"), "oracle": (*_SQL, "oracle"),
    "plsql": (*_SQL, "oracle"), "hive": (*_SQL, "apache-hive"), "hql": (*_SQL, "apache-hive"),
    "html": ("html", "html", None), "htm": ("html", "html", None), "xhtml": ("html", "html", None),
    "js": ("javascript", "ecmascript", None), "javascript": ("javascript", "ecmascript", None),
    "ecmascript": ("javascript", "ecmascript", None), "jsx": ("javascript", "jsx", None),
    "ts": ("typescript", "typescript", None), "typescript": ("typescript", "typescript", None),
    "tsx": ("typescript", "tsx", None),
    "css": ("css", "css", None), "scss": ("css", "scss", None), "sass": ("css", "sass", None),
    "less": ("css", "less", None),
    "json": ("json", "json", None),
    "xml": ("xml", "xml", None), "svg": ("xml", "svg", None), "xsl": ("xml", "xslt", None),
    "xslt": ("xml", "xslt", None), "xsd": ("xml", "xsd", None),
    "yaml": ("yaml", "yaml", None), "yml": ("yaml", "yaml", None),
    "markdown": ("markdown", "markdown", None), "md": ("markdown", "markdown", None),
    "python": ("python", "python", None), "py": ("python", "python", None),
    "bash": ("bash", "bash", None), "sh": ("bash", "bash", None), "shell": ("bash", "bash", None),
    "zsh": ("bash", "bash", None),
    "lua": ("lua", "lua", None), "ruby": ("ruby", "ruby", None), "rb": ("ruby", "ruby", None),
    "go": ("go", "go", None), "rust": ("rust", "rust", None), "rs": ("rust", "rust", None), "c": ("c", "c", None),
    "perl": ("perl", "perl", None), "ini": ("ini", "ini", None), "diff": ("diff", "diff", None),
}
# the words that a marker adds to the name of the language (SQL_QUERY, HTML_TEMPLATE, END_JS): they say nothing about it
_NOISE = frozenset({
    "eot", "eof", "eod", "eos", "end", "doc", "document", "query", "queries", "stmt", "statement", "template", "tpl",
    "block", "code", "text", "src", "source", "data", "content", "markup", "snippet", "body", "script", "heredoc",
    "nowdoc",
})

# the Howl modes that mark up text: the references to files and the ids of a text in one of them are things to follow
MARKUP_MODES = frozenset({"html", "xml", "css"})

# the languages of the Howl modes (the languages of ogmkdev.languages) that a place in a part of the mode can be asked about: a
# mode names several (css: css, scss, sass, less), as the labels do
MODE_LANGUAGES: Dict[str, FrozenSet[str]] = {}
for _mode, _language, _dialect in LABELS.values():
    MODE_LANGUAGES[_mode] = MODE_LANGUAGES.get(_mode, frozenset()) | {_language}


def language_for_label(label: str) -> Optional[Named]:
    """The language that the label of a heredoc or nowdoc names, None for a label that names none (EOT, TEXT, HEREDOC).

    The label is a name of :data:`LABELS` in any case. It may have the ``EO`` of a marker in front (EOSQL), digits behind
    (SQL2), or words of :data:`_NOISE` around the name, joined by ``_`` (SQL_QUERY, END_HTML). A label that names two
    languages names none (SQL_HTML)."""
    word = label.lower()
    found = LABELS.get(word) or LABELS.get(word.rstrip("0123456789"))
    if found is not None:
        return found
    if word.startswith("eo") and word[2:] in LABELS:
        return LABELS[word[2:]]
    parts = [part.rstrip("0123456789") or part for part in word.split("_") if part]
    named = [part for part in parts if part in LABELS]
    others = [part for part in parts if part not in LABELS]
    if len(named) == 1 and all(part in _NOISE for part in others):
        return LABELS[named[0]]
    return None


@dataclass(frozen=True)
class Region:
    """A part of a text that is written in another language: where it is, and which language it is.

    ``start`` and ``end`` are character offsets of the text of the file: the part runs from the first character after the
    line that opens the heredoc to the start of the line that closes it, so it is made of whole lines. ``holes`` are the
    stretches of it that belong to the language of the file (the interpolations of a heredoc), offsets of the file too."""

    mode: str                           # the Howl mode of the language: sql, html, javascript ...
    language: str                       # the language of ogmkdev.languages (ecmascript for the mode javascript)
    dialect: Optional[str]              # the SQL dialect the label names, else None
    label: str                          # the label of the heredoc
    start: int
    end: int
    line: int                           # the line of the file the part starts in (1-based)
    holes: Tuple[Tuple[int, int], ...] = ()

    def text(self, source: str, mask: str = "x") -> str:
        """The text of the part. Each hole is made ``mask`` characters of the same length: a text of the language with a name
        in the place of the PHP that is in it, which is what a check of the language can read. The last character of each hole
        differs from that of the hole before it (a letter, or a digit for a ``mask`` that is one), so that two holes are not two
        equal names: ``id="a-{$x}"`` and ``id="a-{$y}"`` are no duplicate."""
        marks = "0123456789" if mask.isdigit() else "abcdefghijklmnopqrstuvwxyz"
        body = source[self.start:self.end]
        for number, (first, last) in reversed(list(enumerate(self.holes))):
            filler = mask * (last - first - 1) + marks[number % len(marks)]
            body = body[:first - self.start] + filler + body[last - self.start:]
        return body

    def contains(self, offset: int) -> bool:
        """Whether the character at the offset is of this language: in the part, and in none of its holes."""
        return self.start <= offset < self.end and not any(first <= offset < last for first, last in self.holes)


def interpolations(body: str) -> List[Tuple[int, int]]:
    """The stretches of the text of a heredoc that are PHP, as offsets in the text. Howl's PHP lexer reads them: the rule of an
    interpolation, tried where a ``$`` or ``{`` is that no backslash escapes (``\\$x`` is text)."""
    return howl_php_lexer.interpolations(body)


def _php_regions(source: str, holes: bool) -> List[Region]:
    found: List[Region] = []
    for span in heredoc.scan(source).spans:
        named = language_for_label(span.label)
        if named is None or span.body_end <= span.body_start:
            continue
        mode, language, dialect = named
        inside: Tuple[Tuple[int, int], ...] = ()
        if holes and span.kind == "heredoc":
            body = source[span.body_start:span.body_end]
            inside = tuple((span.body_start + first, span.body_start + last) for first, last in interpolations(body))
        found.append(Region(mode, language, dialect, span.label, span.body_start, span.body_end,
                            source.count("\n", 0, span.body_start) + 1, inside))
    return found


# the modes of the files that hold parts of other languages, and how each finds them
HOSTS: Dict[str, Callable[[str, bool], List[Region]]] = {"php": _php_regions}


def _php_bodies(source: str) -> List[Tuple[int, int]]:
    return [(span.body_start, span.body_end) for span in heredoc.scan(source).spans]


# the modes of the files that hold texts that are not code (the body of every heredoc and nowdoc), and how each finds them
BODIES: Dict[str, Callable[[str], List[Tuple[int, int]]]] = {"php": _php_bodies}


def host_text(source: str, host_mode: str) -> str:
    """The text of a file as the language of the file reads it: the bodies of its heredocs and nowdocs (those of the parts and
    the others) are strings, not code, so each of their characters is a space and only the line breaks stay. A comment of the
    language of the file is looked for in this text, not a line of a heredoc that looks like one."""
    finder = BODIES.get(host_mode)
    if finder is None or not source:
        return source
    pieces: List[str] = []
    position = 0
    for start, end in finder(source):
        if start < position:
            continue
        pieces.append(source[position:start])
        pieces.append(_BLANK.sub(" ", source[start:end]))
        position = end
    pieces.append(source[position:])
    return "".join(pieces)


def part_languages(host_mode: str) -> Dict[str, Tuple[str, Optional[str]]]:
    """The languages that the parts of a file in the Howl mode ``host_mode`` can be written in, as the language and dialect that
    the label of each Howl mode names (``sql``, ``css``, ``javascript``): what a file of that mode has, for the editor to
    have ready before a part of that language is typed. Empty for a file that holds no parts."""
    if host_mode not in HOSTS:
        return {}
    return {mode: (language, dialect) for label, (mode, language, dialect) in LABELS.items() if label == mode}


def regions(source: str, host_mode: str, holes: bool = True) -> List[Region]:
    """The parts of the text of a file in the Howl mode ``host_mode`` that are written in another language, in order. Without
    ``holes`` the interpolations are not looked for (what only needs the language and the place of a part does not need them)."""
    finder = HOSTS.get(host_mode)
    return finder(source, holes) if finder is not None and source else []


def region_at(found: Sequence[Region], offset: int) -> Optional[Region]:
    """The part that the character at the offset belongs to, None when it is of the language of the file (a hole is)."""
    for region in found:
        if region.contains(offset):
            return region
    return None
