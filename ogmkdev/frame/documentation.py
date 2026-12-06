"""The documentation of the words that the index declares, as toasts: a short one while the mouse rests on a word (the declaration
and the first sentence of its doc comment) and the whole one when it stays (the description, the tags, and the way on: every type
that the comment names and the index knows, every ``@see`` and ``{@link}``, is a word of the text that leads on, and so are the
supertypes of the declaration; and what can be done with the declaration).

A toast is the box of ``ogmkdev.kit.interact``: the frame shows it next to the mouse, and clicking a word of it that leads on goes
on to the documentation of what it names, with a way back (``Trail``). An address (``@see https://...``) leads to the browser. This
module knows no toolkit; it asks the index for declarations (``lookup``) and ``htmldoc`` for the doc comment above one, so what a
tip says is what is in the file now. The stripe of a toast is the colour of the language of the declaration (``langcolors``).
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, List, Optional, Sequence, Tuple

from .. import htmldoc, langcolors
from ..kit.interact import Action, Link, Ref, Toast

# the words of a type that are no declarations of the project (the index is asked for the others)
BUILTIN_TYPES = frozenset("""int integer float double string bool boolean array object mixed void null never self static parent
callable iterable resource true false numeric number any unknown undefined this""".split())
TYPE_WORD = re.compile(r"\\?[A-Za-z_][\w\\]*(?:::[A-Za-z_]\w*)?")
INLINE_TAG = re.compile(r"\{@(?:link|linkplain|see)\s+([^\s}]+)(?:\s+([^}]*))?\}")
TYPED_TAGS = frozenset({"param", "return", "throws", "var", "property", "property-read", "property-write", "yields"})
REFERRING_TAGS = frozenset({"see", "uses", "link", "covers", "used-by", "extends", "implements", "mixin"})
MAX_LINKS = 8        # the supertypes and traits a toast leads on to
MAX_LISTED = 8       # the declarations of a word that has several, in a toast
MAX_SIGNATURE = 140  # the characters of a declaration that a title keeps


def type_names(text: str) -> List[str]:
    """The names a type or a reference mentions, in order and once each: ``?Shop\\Cart|null`` and ``array<string, Cart>`` name
    ``Shop\\Cart`` and ``Cart``. The words of the languages (``int``, ``string``, ``void`` ...) are no names."""
    found: List[str] = []
    for word in TYPE_WORD.findall(text or ""):
        name = word.lstrip("\\")
        if name and name.lower() not in BUILTIN_TYPES and name not in found:
            found.append(name)
    return found


def signature_of(entry: htmldoc.Entry) -> str:
    """The declaration as one line: the line of the file with its opening brace and the like taken off."""
    text = re.sub(r"\s+", " ", entry.signature).strip().rstrip("{;:").rstrip()
    return text if len(text) <= MAX_SIGNATURE else text[:MAX_SIGNATURE - 1].rstrip() + "…"


def tag_line(tag: htmldoc.Tag) -> str:
    """A tag of a doc comment as a line: ``@param Shape $shape the shape``."""
    return " ".join(part for part in (f"@{tag.name}", tag.type, tag.subject, tag.text) if part)


class _Text:
    """A text that is made piece by piece, with the words of it that lead on."""

    def __init__(self) -> None:
        self._parts: List[str] = []
        self._length = 0
        self.refs: List[Ref] = []

    def add(self, text: str, link: Optional[Link] = None) -> "_Text":
        """Appends ``text``; it leads on by ``link`` when there is one."""
        if text:
            if link is not None:
                self.refs.append(Ref(self._length, self._length + len(text), link))
            self._parts.append(text)
            self._length += len(text)
        return self

    def paragraph(self) -> "_Text":
        """Starts a paragraph: a blank line after what is there."""
        return self.add("\n\n") if self._length else self

    @property
    def text(self) -> str:
        return "".join(self._parts)


class Documentation:
    """Gives the toasts for the declarations of a word. ``lookup`` gives the declarations of a name (the index), ``navigator``
    opens a place and lists usages; ``reader`` gives the entry of a declaration (the doc comment above it)."""

    def __init__(self, lookup: Callable[[str], Sequence[Any]], navigator: Any,
                 reader: Callable[[Any], htmldoc.Entry] = htmldoc.entry_of) -> None:
        self._lookup = lookup
        self._navigator = navigator
        self._reader = reader

    # --------------------------------------------------------------------------------------------- the short one

    def short(self, word: str, symbols: Sequence[Any]) -> Optional[Toast]:
        """What a tip says while the mouse rests on the word: the declaration and the first sentence of its comment; for a word
        with several declarations how many there are and where."""
        if not symbols:
            return None
        language = self._language(symbols)
        if len(symbols) > 1:
            rows = [f"{symbol.kind} {symbol.name}   {self._where(symbol)}" for symbol in symbols[:MAX_LISTED]]
            more = len(symbols) - MAX_LISTED
            if more > 0:
                rows.append(f"… and {more} more")
            return Toast("doc", f"{len(symbols)} definitions of {word}", "\n".join(rows), language=language)
        entry = self._reader(symbols[0])
        text = _Text()
        if entry.doc and entry.doc.summary:
            self._inline(text, entry.doc.summary, symbols[0])
        return Toast("doc", signature_of(entry), text.text, refs=tuple(text.refs), language=language)

    # ------------------------------------------------------------------------------------------ the whole one

    def whole(self, word: str, symbols: Sequence[Any]) -> Optional[Toast]:
        """What a tip says when the mouse stays: the whole comment, the places to go on to and what can be done with the
        declaration. A word with several declarations leads on to the whole of each."""
        if not symbols:
            return None
        if len(symbols) > 1:
            links = tuple(Link(f"{symbol.kind} {symbol.name}   {self._where(symbol)}", self._lazily(symbol.name, [symbol]),
                               self._target(symbol)) for symbol in symbols[:MAX_LISTED])
            return Toast("doc", f"{len(symbols)} definitions of {word}", "", links=links, priority=1,
                         language=self._language(symbols))
        return self._one(word, symbols[0])

    def _one(self, word: str, symbol: Any) -> Toast:
        entry = self._reader(symbol)
        doc = entry.doc
        text = _Text()
        if doc is not None:
            for paragraph in [doc.summary] + list(doc.description):
                if paragraph:
                    self._inline(text.paragraph(), paragraph, symbol)
            if doc.tags:
                text.paragraph()
                for number, tag in enumerate(doc.tags):
                    self._tag(text.add("\n") if number else text, tag, symbol)
        text.paragraph().add(f"{symbol.kind} · {self._where(symbol)}")
        links = tuple(Link(self._label(found), self._lazily(name, found), self._target(found[0]))
                      for name, found in self._inherited(symbol))
        member = getattr(symbol, "member", "") or word
        actions = (Action("Go to Declaration", lambda: self._navigator.open_place(symbol.file, symbol.line, symbol.column or 1)),
                   Action("Open Beside", lambda: self._navigator.open_beside(symbol.file, symbol.line, symbol.column or 1)),
                   Action("Find Usages", lambda: self._navigator.find_usages_of(member)))
        return Toast("doc", signature_of(entry), text.text, links=links, actions=actions, refs=tuple(text.refs),
                     mark=(symbol.line, symbol.column or 1, symbol.line, symbol.column or 1), priority=1,
                     language=self._language([symbol]))

    # --------------------------------------------------------------------------------------------- the text

    def _tag(self, out: _Text, tag: htmldoc.Tag, symbol: Any) -> None:
        """A tag as a line (``tag_line``), with the words that lead on: the types of the tags that have one, the name that an
        ``@see`` and the like refer to, and the ``{@link}`` of its text."""
        out.add(f"@{tag.name}")
        if tag.type:
            self._type(out.add(" "), tag.type, symbol)
        if tag.subject:
            out.add(f" {tag.subject}")
        if not tag.text:
            return
        out.add(" ")
        if tag.name in REFERRING_TAGS and not tag.type and not tag.subject:
            first, _, rest = tag.text.partition(" ")
            if "://" in first:  # an address leads to the browser
                out.add(first, self._reference(first))
            else:               # a name or a type as it is written
                self._type(out, first, symbol)
            if rest:
                self._inline(out.add(" "), rest, symbol)
        else:
            self._inline(out, tag.text, symbol)

    def _type(self, out: _Text, text: str, symbol: Any) -> None:
        """A type as it is written (``?Shop\\Cart|null``): the names that the index declares lead on to their documentation."""
        at = 0
        for match in TYPE_WORD.finditer(text):
            name = match.group(0).lstrip("\\")
            link = self._reference(name, symbol) if name and name.lower() not in BUILTIN_TYPES else None
            if link is not None:
                out.add(text[at:match.start()]).add(match.group(0), link)
                at = match.end()
        out.add(text[at:])

    def _inline(self, out: _Text, text: str, symbol: Any) -> None:
        """A text of the comment: ``{@link Cart}`` and ``{@link Cart the cart}`` are the name (or the words after it) and lead on
        to it when the index knows it."""
        at = 0
        for match in INLINE_TAG.finditer(text):
            out.add(text[at:match.start()])
            out.add((match.group(2) or "").strip() or match.group(1), self._reference(match.group(1), symbol))
            at = match.end()
        out.add(text[at:])

    # ----------------------------------------------------------------------------------------------------- helpers

    def _reference(self, target: str, symbol: Any = None) -> Optional[Link]:
        """The link that a name or an address in a comment makes: to the documentation of what the index declares under the
        name, or to the page of an address; None for a word that leads nowhere."""
        if "://" in target:
            address = target.rstrip(".,;)")
            return Link(address, None, address)
        name = target.strip().rstrip("().,;:")
        if not TYPE_WORD.fullmatch(name):
            return None
        found = self._declared(name.lstrip("\\"), symbol)
        return Link(name.lstrip("\\"), self._lazily(name, found), self._target(found[0])) if found else None

    def _declared(self, name: str, symbol: Any = None) -> List[Any]:
        """What the index declares under a name, not the symbol the comment is of; a member (``Cart::total``) that it does not
        know leads to its class."""
        found = [other for other in self._lookup(name) or [] if other != symbol]
        if not found and "::" in name:
            found = [other for other in self._lookup(name.split("::", 1)[0]) or [] if other != symbol]
        return found

    def _inherited(self, symbol: Any) -> List[Tuple[str, List[Any]]]:
        """The (name, declarations) of the supertypes and traits of a declaration, as far as the index declares them (the
        words of the comment lead on in its text)."""
        reached: List[Tuple[str, List[Any]]] = []
        for name in [word for text in list(getattr(symbol, "supertypes", ())) + list(getattr(symbol, "traits", ()))
                     for word in type_names(text)]:
            if any(name == known for known, _ in reached):
                continue
            declared = self._declared(name, symbol)
            if declared and not any(declared[0] == other[0] for _, other in reached):
                reached.append((name, declared))
            if len(reached) >= MAX_LINKS:
                break
        return reached

    def _lazily(self, name: str, symbols: Sequence[Any]) -> Callable[[], Optional[Toast]]:
        """The next toast of a link, made when the link is followed (the file is read then, not for every link of a toast)."""
        found = list(symbols)
        return lambda: self.whole(name, found)

    @staticmethod
    def _language(symbols: Sequence[Any]) -> str:
        """The language of the declarations (the key of its colour); none when they are of several, or of plain text."""
        keys = {langcolors.key_of(symbol.file) for symbol in symbols}
        key = keys.pop() if len(keys) == 1 else langcolors.TEXT
        return "" if key == langcolors.TEXT else key

    @staticmethod
    def _label(found: Sequence[Any]) -> str:
        symbol = found[0]
        return symbol.short if hasattr(symbol, "short") else symbol.name

    @staticmethod
    def _target(symbol: Any) -> str:
        return f"{symbol.file}:{symbol.line}"

    @staticmethod
    def _where(symbol: Any) -> str:
        return f"{os.path.basename(symbol.file)}:{symbol.line}"


def place_of(target: str) -> Optional[tuple]:
    """(path, line) of a link's ``target`` that names a place (``/p/src/Cart.php:5``), None for an address or anything else."""
    path, _, line = target.rpartition(":")
    if path and line.isdigit() and "://" not in target:
        return path, int(line)
    return None
