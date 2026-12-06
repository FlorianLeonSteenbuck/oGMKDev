"""TODO words inside comments, found in the files of the workspace (no GUI code here).

Keywords come from the setting ogmkdev_todo_keywords (``FIXME:1,TODO:3``: the number is the
priority, 1 the most urgent). Comments are found per language: line comments (``//``, ``#``,
``--``) and block comments (``/* */``, ``<!-- -->``); strings are skipped. A part of a file that is written in another
language (the text of a PHP heredoc named SQL) has the comments of its language.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import injection, languages

DEFAULT_KEYWORDS = "FIXME:1,XXX:2,HACK:2,TODO:3,NOTE:5"
# the keywords with a style of their own (Settings: Colors / TODO / <keyword>); the other keywords have the standard style
STYLED_KEYWORDS = ("FIXME", "XXX", "HACK", "TODO", "NOTE")
STANDARD_KIND = "todo"

# (line comment markers, block comment (start, end)) per language
_C_LIKE = (("//",), ("/*", "*/"))
COMMENT_RULES: Dict[str, Tuple[Tuple[str, ...], Optional[Tuple[str, str]]]] = {
    "php": (("//", "#"), ("/*", "*/")),
    "ecmascript": _C_LIKE,
    "typescript": _C_LIKE,
    "tsx": _C_LIKE,
    "jsx": _C_LIKE,
    "css": ((), ("/*", "*/")),
    "python": (("#",), None),
    "pypy": (("#",), None),
    "sql": (("--",), ("/*", "*/")),
    "html": ((), ("<!--", "-->")),
    "markdown": ((), ("<!--", "-->")),
    "baredown": ((), ("<!--", "-->")),
    "xml": ((), ("<!--", "-->")),
    "svg": ((), ("<!--", "-->")),
    "xslt": ((), ("<!--", "-->")),
    "xsd": ((), ("<!--", "-->")),
    "yaml": (("#",), None),
    "bash": (("#",), None),
    "ruby": (("#",), None),
    "perl": (("#",), None),
    "ini": ((";", "#"), None),
    "lua": (("--",), ("--[[", "]]")),
    "go": _C_LIKE,
    "rust": _C_LIKE,
    "c": _C_LIKE,
}


@dataclass(frozen=True)
class Todo:
    path: str
    line: int
    keyword: str
    priority: int
    text: str


def parse_keywords(text: str) -> List[Tuple[str, int]]:
    """``FIXME:1,TODO:3`` to [("FIXME", 1), ("TODO", 3)]; entries that do not parse are skipped."""
    keywords = []
    for entry in re.split(r"[,\s]+", text or ""):
        match = re.fullmatch(r"(\w+):(\d+)", entry)
        if match:
            keywords.append((match.group(1), int(match.group(2))))
    return keywords


def comment_lines(text: str, line_markers: Sequence[str], block: Optional[Tuple[str, str]]) -> List[Tuple[int, str]]:
    """(line number, comment text on that line) for every comment in ``text``. Quotes start a string, whose text has no
    comments, except in markup (comments ``<!-- -->``), where an apostrophe or a quote is a character of the text."""
    found: List[Tuple[int, str]] = []
    line = 1
    index = 0
    end_of_text = len(text)
    quotes = "" if block and block[0] == "<!--" else "\"'`"
    quote: Optional[str] = None
    while index < end_of_text:
        char = text[index]
        if char == "\n":
            line += 1
            index += 1
            continue
        if quote:
            if char == "\\" and index + 1 < end_of_text and text[index + 1] != "\n":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in quotes:
            quote = char
            index += 1
            continue
        if block and text.startswith(block[0], index):
            close = text.find(block[1], index + len(block[0]))
            stop = end_of_text if close < 0 else close + len(block[1])
            for offset, piece in enumerate(text[index:stop].split("\n")):
                found.append((line + offset, piece))
            line += text[index:stop].count("\n")
            index = stop
            continue
        marker = next((m for m in line_markers if text.startswith(m, index)), None)
        if marker:
            stop = text.find("\n", index)
            stop = end_of_text if stop < 0 else stop
            found.append((line, text[index:stop]))
            index = stop
            continue
        index += 1
    return found


def todos_in_text(path: str, text: str, keywords: Sequence[Tuple[str, int]], language: Optional[str] = None) -> List[Todo]:
    """The TODO words in the comments of a text. The comments are those of the language of the file; a part of the file that
    is written in another language (the text of a PHP heredoc named SQL, see :mod:`ogmkdev.injection`) has the comments of
    its language, and the other heredocs and nowdocs are strings, with no comments in them."""
    language = language or languages.detect(path).language
    found = _todos_in(path, injection.host_text(text, language), keywords, language)
    for region in injection.regions(text, language, holes=False):
        for todo in _todos_in(path, text[region.start:region.end], keywords, region.language):
            found.append(replace(todo, line=todo.line + region.line - 1))
    return sorted(found, key=lambda todo: todo.line)


def _todos_in(path: str, text: str, keywords: Sequence[Tuple[str, int]], language: str) -> List[Todo]:
    rules = COMMENT_RULES.get(language)
    if not rules or not keywords:
        return []
    markers, block = rules
    priorities = dict(keywords)
    pattern = re.compile(r"\b(" + "|".join(re.escape(word) for word, _ in keywords) + r")\b")
    result: List[Todo] = []
    for line, comment in comment_lines(text, markers, block):
        for match in pattern.finditer(comment):
            word = match.group(1)
            result.append(Todo(path, line, word, priorities[word], comment[match.start():].strip()[:200]))
    return result


def todos_in_file(path: str, keywords: Sequence[Tuple[str, int]]) -> List[Todo]:
    try:
        if os.path.getsize(path) > 2_000_000:
            return []
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError):
        return []
    return todos_in_text(path, text, keywords)


def mark_kind(keyword: str) -> str:
    """The kind of the TODO words of a keyword: it names their highlight in Howl, todo-fixme for FIXME and so on for the
    keywords with a style of their own; the standard kind (todo) for the others."""
    return f"todo-{keyword.lower()}" if keyword in STYLED_KEYWORDS else STANDARD_KIND


def todo_marks(path: str, text: str, keywords: Sequence[Tuple[str, int]]) -> List[Tuple[int, int, int, str, str]]:
    """The TODO words of a file as editor hints: (line, start, end, kind, message) with columns 1-based and end
    exclusive, the kind as mark_kind gives it. The span is the keyword's first occurrence in its line; the message is the
    comment from the keyword."""
    lines = text.split("\n")
    marks: List[Tuple[int, int, int, str, str]] = []
    for todo in todos_in_text(path, text, keywords):
        column = lines[todo.line - 1].find(todo.keyword)
        if column >= 0:
            marks.append((todo.line, column + 1, column + 1 + len(todo.keyword), mark_kind(todo.keyword), todo.text))
    return marks


class TodoCache:
    """The TODO words of the workspace files, kept between refreshes: a file is read again only when its modification
    time or size changed, or when the keywords did. The list is then updated like the index, not read anew each time."""

    def __init__(self) -> None:
        self._entries: Dict[str, Tuple[int, int, Tuple[Tuple[str, int], ...], List[Todo]]] = {}

    def collect(self, paths: Iterable[str], keywords: Sequence[Tuple[str, int]]) -> List[Todo]:
        key = tuple(keywords)
        found: List[Todo] = []
        seen = set()
        for path in paths:
            seen.add(path)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            entry = self._entries.get(path)
            if entry is None or entry[0] != stat.st_mtime_ns or entry[1] != stat.st_size or entry[2] != key:
                entry = (stat.st_mtime_ns, stat.st_size, key, todos_in_file(path, keywords))
                self._entries[path] = entry
            found.extend(entry[3])
        for path in [path for path in self._entries if path not in seen]:
            del self._entries[path]  # the file is gone or no longer in the workspace
        return sorted(found, key=lambda todo: (todo.priority, todo.path, todo.line))


def todos_in_files(paths: Iterable[str], keywords: Sequence[Tuple[str, int]]) -> List[Todo]:
    found: List[Todo] = []
    for path in paths:
        found.extend(todos_in_file(path, keywords))
    return sorted(found, key=lambda todo: (todo.priority, todo.path, todo.line))
