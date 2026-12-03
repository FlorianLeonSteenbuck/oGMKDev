"""Pattern matching with the semantics of LPeg 0.10.2, the library Howl's lexers are written with.

Howl colours its text with lexers written in MoonScript on top of LPeg (``howl/bundles/*/*_lexer.moon``). Their rules are
ported to Python here, so that the colours come from the Python services. The patterns keep LPeg's behaviour: the first
alternative that matches is taken and not tried again, a repetition never gives back what it matched, a lookbehind
``B(p)`` looks at the text one character back and consumes nothing.

A pattern matches at a position of a text: ``pattern.match(subject, pos, caps)`` returns the position after the match, or
-1 when it does not match. The values it captures are appended to ``caps``; when a match fails, ``caps`` is left as it
was. Positions are 0-based indexes of the text and ends are exclusive, so a token is ``text[start:end]``.

The operators read like the Lua ones of LPeg: ``p * q`` is a sequence, ``p + q`` a choice, ``p ** n`` a repetition
(``p ** -n`` at most n times), ``-p`` a 'not' that consumes nothing, ``~p`` an 'and' that consumes nothing, and ``p - q``
matches p where q does not match. A Python string stands for the literal pattern.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Union


class Token(NamedTuple):
    """A captured style: the style name of a span of the text, the end exclusive."""
    kind: str
    start: int
    end: int


class Subject:
    """The text that is matched, and the groups (``Cg`` with a name) that its captures stored."""
    __slots__ = ("text", "groups")

    def __init__(self, text: str) -> None:
        self.text = text
        self.groups: Dict[str, List[Any]] = {}


class Pattern:
    """A pattern. Subclasses implement :meth:`match`."""
    __slots__ = ()

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        raise NotImplementedError

    def __mul__(self, other: Any) -> "Pattern":
        return Seq([self, lift(other)])

    def __rmul__(self, other: Any) -> "Pattern":
        return Seq([lift(other), self])

    def __add__(self, other: Any) -> "Pattern":
        return Alt([self, lift(other)])

    def __radd__(self, other: Any) -> "Pattern":
        return Alt([lift(other), self])

    def __pow__(self, count: int) -> "Pattern":
        return Rep(self, count)

    def __neg__(self) -> "Pattern":
        return Not(self)

    def __invert__(self) -> "Pattern":
        return And(self)

    def __sub__(self, other: Any) -> "Pattern":
        return Seq([Not(lift(other)), self])

    def __rsub__(self, other: Any) -> "Pattern":
        return Seq([Not(self), lift(other)])


class Lit(Pattern):
    """A literal string."""
    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        return pos + len(self.text) if subject.text.startswith(self.text, pos) else -1


class Chars(Pattern):
    """One character of a set (S and R)."""
    __slots__ = ("chars",)

    def __init__(self, chars: FrozenSet[str]) -> None:
        self.chars = chars

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        if pos < len(subject.text) and subject.text[pos] in self.chars:
            return pos + 1
        return -1


class Count(Pattern):
    """A number of characters, whatever they are (P(n))."""
    __slots__ = ("count",)

    def __init__(self, count: int) -> None:
        self.count = count

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        end = pos + self.count
        return end if end <= len(subject.text) else -1


class Empty(Pattern):
    """The empty pattern: matches, consumes nothing (P(true))."""
    __slots__ = ()

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        return pos


class Seq(Pattern):
    """The patterns one after another."""
    __slots__ = ("parts",)

    def __init__(self, parts: Sequence[Pattern]) -> None:
        flat: List[Pattern] = []
        for part in parts:
            flat.extend(part.parts if type(part) is Seq else [part])
        self.parts = flat

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        mark = len(caps)
        for part in self.parts:
            pos = part.match(subject, pos, caps)
            if pos < 0:
                del caps[mark:]
                return -1
        return pos


class Alt(Pattern):
    """The first of the patterns that matches (ordered choice)."""
    __slots__ = ("alternatives",)

    def __init__(self, alternatives: Sequence[Pattern]) -> None:
        flat: List[Pattern] = []
        for alternative in alternatives:
            flat.extend(alternative.alternatives if type(alternative) is Alt else [alternative])
        self.alternatives = flat

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        for alternative in self.alternatives:
            end = alternative.match(subject, pos, caps)
            if end >= 0:
                return end
        return -1


class Rep(Pattern):
    """A repetition: ``count`` or more matches, taken greedily and never given back. A negative count is 'at most'."""
    __slots__ = ("pattern", "minimum", "maximum")

    def __init__(self, pattern: Pattern, count: int) -> None:
        self.pattern = pattern
        self.minimum = 0 if count < 0 else count
        self.maximum = -count if count < 0 else None

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        mark = len(caps)
        found = 0
        while self.maximum is None or found < self.maximum:
            end = self.pattern.match(subject, pos, caps)
            if end < 0:
                break
            found += 1
            if end == pos:  # an empty match does not repeat
                break
            pos = end
        if found < self.minimum:
            del caps[mark:]
            return -1
        return pos


class Not(Pattern):
    """Matches where its pattern does not match, and consumes nothing (-p)."""
    __slots__ = ("pattern",)

    def __init__(self, pattern: Pattern) -> None:
        self.pattern = pattern

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        return -1 if self.pattern.match(subject, pos, []) >= 0 else pos


class And(Pattern):
    """Matches where its pattern matches, and consumes nothing (#p, written ~p here)."""
    __slots__ = ("pattern",)

    def __init__(self, pattern: Pattern) -> None:
        self.pattern = pattern

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        return pos if self.pattern.match(subject, pos, []) >= 0 else -1


class Behind(Pattern):
    """A lookbehind, B(p): p matches at ``delta`` characters before the position. It consumes nothing, and the match of p
    does not have to end at the position (LPeg 0.10 semantics, which Howl's lexers rely on)."""
    __slots__ = ("pattern", "delta")

    def __init__(self, pattern: Pattern, delta: int = 1) -> None:
        self.pattern = pattern
        self.delta = delta

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        start = pos - self.delta
        if start < 0:
            return -1
        return pos if self.pattern.match(subject, start, []) >= 0 else -1


class Capture(Pattern):
    """A style: the text the pattern matches is a token of the given kind (lpeg_lexer's capture)."""
    __slots__ = ("kind", "pattern")

    def __init__(self, kind: str, pattern: Pattern) -> None:
        self.kind = kind
        self.pattern = pattern

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        end = self.pattern.match(subject, pos, [])
        if end < 0:
            return -1
        caps.append(Token(self.kind, pos, end))
        return end


class Constant(Pattern):
    """A value that matches nothing (Cc)."""
    __slots__ = ("value",)

    def __init__(self, value: Any) -> None:
        self.value = value

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        caps.append(self.value)
        return pos


class Position(Pattern):
    """The current position (Cp)."""
    __slots__ = ()

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        caps.append(pos)
        return pos


class Substring(Pattern):
    """The text the pattern matches, followed by its own captures (C)."""
    __slots__ = ("pattern",)

    def __init__(self, pattern: Pattern) -> None:
        self.pattern = pattern

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        inner: List[Any] = []
        end = self.pattern.match(subject, pos, inner)
        if end < 0:
            return -1
        caps.append(subject.text[pos:end])
        caps.extend(inner)
        return end


class Group(Pattern):
    """A group (Cg). Anonymous, it passes its captures on. Named, it stores them for a back capture and captures nothing
    itself. Without captures of its own, a named group stores the text it matched."""
    __slots__ = ("pattern", "name")

    def __init__(self, pattern: Pattern, name: Optional[str] = None) -> None:
        self.pattern = pattern
        self.name = name

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        if self.name is None:
            return self.pattern.match(subject, pos, caps)
        inner: List[Any] = []
        end = self.pattern.match(subject, pos, inner)
        if end < 0:
            return -1
        subject.groups[self.name] = inner or [subject.text[pos:end]]
        return end


class BackReference(Pattern):
    """The values of the most recent named group of that name (Cb). It consumes nothing."""
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        values = subject.groups.get(self.name)
        if values is None:
            return -1
        caps.extend(values)
        return pos


class Table(Pattern):
    """The captures of the pattern as one list (Ct). The list is a single capture of the enclosing pattern."""
    __slots__ = ("pattern",)

    def __init__(self, pattern: Pattern) -> None:
        self.pattern = pattern

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        inner: List[Any] = []
        end = self.pattern.match(subject, pos, inner)
        if end < 0:
            return -1
        caps.append(inner)
        return end


# What a match-time function returns: False or None to fail, True to keep the position, a position to move to, or a
# tuple (position, captured values...)
MatchTimeResult = Union[None, bool, int, tuple]


class MatchTime(Pattern):
    """A match-time capture (Cmt): ``function(text, end, *values)`` decides the match after the pattern matched. Its values
    are the captures of the pattern, or the text the pattern matched when it has no captures (as in LPeg); the captures of
    the match are the values the function returns."""
    __slots__ = ("pattern", "function")

    def __init__(self, pattern: Pattern, function: Callable[..., MatchTimeResult]) -> None:
        self.pattern = pattern
        self.function = function

    def match(self, subject: Subject, pos: int, caps: List[Any]) -> int:
        values: List[Any] = []
        end = self.pattern.match(subject, pos, values)
        if end < 0:
            return -1
        if not values:  # no captures of its own: the function gets the text the pattern matched
            values.append(subject.text[pos:end])
        result = self.function(subject.text, end, *values)
        if result is None or result is False:
            return -1
        if result is True:
            return end
        if isinstance(result, tuple):
            moved, extra = result[0], result[1:]
        else:
            moved, extra = result, ()
        if moved is True:
            moved = end
        if moved < end or moved > len(subject.text):
            return -1
        caps.extend(extra)
        return moved


def lift(value: Any) -> Pattern:
    """The pattern for a value: a pattern is itself, a string is the literal, an int is P(n), True is the empty pattern."""
    if isinstance(value, Pattern):
        return value
    if isinstance(value, str):
        return Lit(value) if value else Empty()
    if value is True:
        return Empty()
    if value is False:
        return Not(Empty())
    if isinstance(value, int):
        return Count(value) if value >= 0 else Not(Count(-value))
    raise TypeError(f"not a pattern: {value!r}")


def P(value: Any) -> Pattern:
    """LPeg's P: a literal, n characters (n < 0 is 'not n characters'), the empty pattern or the pattern itself."""
    return lift(value)


def S(chars: str) -> Pattern:
    """LPeg's S: one character of the given characters."""
    return Chars(frozenset(chars))


def R(*ranges: str) -> Pattern:
    """LPeg's R: one character in one of the ranges, each given as its first and last character, like 'af'."""
    chars = set()
    for item in ranges:
        for code in range(ord(item[0]), ord(item[1]) + 1):
            chars.add(chr(code))
    return Chars(frozenset(chars))


def B(value: Any, delta: int = 1) -> Pattern:
    """LPeg's B: the pattern matches ``delta`` characters before the position; nothing is consumed."""
    return Behind(lift(value), delta)


def Cc(value: Any) -> Pattern:
    return Constant(value)


def Cp() -> Pattern:
    return Position()


def C(value: Any) -> Pattern:
    return Substring(lift(value))


def Cg(value: Any, name: Optional[str] = None) -> Pattern:
    return Group(lift(value), name)


def Cb(name: str) -> Pattern:
    return BackReference(name)


def Ct(value: Any) -> Pattern:
    return Table(lift(value))


def Cmt(value: Any, function: Callable[..., MatchTimeResult]) -> Pattern:
    return MatchTime(lift(value), function)


def run(pattern: Pattern, text: str) -> List[Any]:
    """Matches the pattern from the start of the text to its end, the way ``Ct(pattern^0)`` does in LPeg. Where the
    pattern does not match at a position, the position moves on by one character. The captures are returned in order."""
    subject = Subject(text)
    caps: List[Any] = []
    pos = 0
    size = len(text)
    while pos < size:
        end = pattern.match(subject, pos, caps)
        pos = end if end > pos else pos + 1
    return caps


def tokens_of(pattern: Pattern, text: str) -> List[Token]:
    """The tokens that :func:`run` captures, in order."""
    return [item for item in run(pattern, text) if isinstance(item, Token)]


def sequence_of(parts: Iterable[Any]) -> Pattern:
    return Seq([lift(part) for part in parts])


def choice_of(alternatives: Iterable[Any]) -> Pattern:
    return Alt([lift(alternative) for alternative in alternatives])
