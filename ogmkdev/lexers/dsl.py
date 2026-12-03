"""The helpers Howl's lexers are written with, on top of :mod:`ogmkdev.lexers.peg`.

This is the Python form of ``howl/lib/howl/util/lpeg_lexer.moon``: the same names where Python allows them (Lua's ``any``
is :func:`any_of`), the same rules, and the same positions as the patterns of LPeg. A lexer is a pattern of captures
(``capture(style, p)``) and :func:`lexer` makes it a tokenizer: where the pattern does not match, the lexer moves on by one
character, so text without a capture is not coloured.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from .peg import (
    Alt, BackReference, C, Capture, Cc, Cg, Chars, Constant, MatchTime, Pattern, Seq, Subject, Token, B, P, R, S, lift,
    run,
)

ANY = P(1)  # any one character
EOS = P(-1)  # the end of the text

_ASCII = [chr(code) for code in range(128)]


def _set(characters: Sequence[str]) -> Pattern:
    return Chars(frozenset(characters))


# the character classes of the C locale, which LPeg's locale patterns use: ASCII only
alpha = _set([c for c in _ASCII if c.isalpha()])
digit = R("09")
alnum = alpha + digit
upper = R("AZ")
lower = R("az")
xdigit = R("09", "af", "AF")
space = S(" \t\n\r\v\f")
punct = _set([c for c in _ASCII if 33 <= ord(c) <= 126 and not c.isalnum()])
cntrl = _set([c for c in _ASCII if ord(c) < 32 or ord(c) == 127])
graph = R("!~")
printable = R(" ~")

blank = S(" \t")
eol = P("\n") + P("\r\n") + P("\r")
word_char = alpha + "_" + digit

# the helper patterns of lpeg_lexer
line_start = -B(1) + B(eol)
float_number = digit ** 0 * P(".") * digit ** 1 * (S("eE") * P("-") ** 0 * digit ** 1) ** 0
hexadecimal = P("0") * S("xX") * xdigit ** 1 * -~(digit + alpha)
hexadecimal_float = (P("0") * S("xX") * xdigit ** 1 * (P(".") * xdigit ** 1) ** 0
                     * (S("pP") * S("-+") ** 0 * xdigit ** 1) ** 0 * -~(digit + alpha))
octal = P("0") * R("17") ** 0 * -~digit


def capture(style: str, pattern: Any) -> Pattern:
    """A token of the style for the text the pattern matches."""
    return Capture(style, lift(pattern))


def any_of(*alternatives: Any) -> Pattern:
    """The first of the patterns that matches (Lua's ``any``). One list argument is taken as the alternatives."""
    if len(alternatives) == 1 and isinstance(alternatives[0], (list, tuple)):
        alternatives = tuple(alternatives[0])
    return Alt([lift(alternative) for alternative in alternatives])


def sequence(*parts: Any) -> Pattern:
    """The patterns one after another (Lua's ``sequence``). One list argument is taken as the parts."""
    if len(parts) == 1 and isinstance(parts[0], (list, tuple)):
        parts = tuple(parts[0])
    return Seq([lift(part) for part in parts])


class Rule(Pattern):
    """A rule of a grammar, by name (Lua's V). The rule is looked up when the pattern is matched, so rules may refer to
    each other: the rules are a dictionary, and the lexer's pattern is the rule it starts with."""
    __slots__ = ("rules", "name")

    def __init__(self, rules: Dict[str, Any], name: str) -> None:
        self.rules = rules
        self.name = name

    def match(self, subject: Any, pos: int, caps: List[Any]) -> int:
        return self.rules[self.name].match(subject, pos, caps)


def word(*words: str) -> Pattern:
    """One of the words, as a whole word: no word character before or after it."""
    return (-B(1) + B(-word_char)) * any_of(*words) * -word_char


def separate(pattern: Any) -> Pattern:
    """The pattern as a whole word."""
    return (-B(1) + B(-word_char)) * lift(pattern) * (-word_char + -~P(1))


def complement(pattern: Any) -> Pattern:
    """One character that the pattern does not match at its start."""
    return ANY - lift(pattern)


class ScanUntil(Pattern):
    """Everything up to the literal stop text, where an escape (a literal) protects the character after it. It matches
    up to the stop without consuming it, or up to the end of the text. Same as LPeg's scan_until for literals."""
    __slots__ = ("stop", "escape")

    def __init__(self, stop: str, escape: Optional[str]) -> None:
        self.stop = stop
        self.escape = escape

    def match(self, subject: Any, pos: int, caps: List[Any]) -> int:
        text = subject.text
        size = len(text)
        if self.escape is None:
            found = text.find(self.stop, pos)
            return found if found >= 0 else size
        escape = self.escape
        while True:
            if text.startswith(escape, pos) and pos + len(escape) < size:
                pos += len(escape) + 1
            elif pos < size and not text.startswith(self.stop, pos):
                pos += 1
            else:
                break
        if text.startswith(self.stop, pos) or pos == size:
            return pos
        return -1


def scan_until(stop: Any, escape: Optional[str] = None) -> Pattern:
    """The text up to the stop: characters that are not the stop, with an escape protecting the character after it."""
    if isinstance(stop, str) and (escape is None or isinstance(escape, str)):
        return ScanUntil(stop, escape)
    stop_pattern = lift(stop)
    skip = -stop_pattern * ANY
    if escape is not None:
        skip = (P(escape) * ANY) + skip
    return (skip ** 0) * (~stop_pattern + EOS)


def scan_to(stop: Any, escape: Optional[str] = None) -> Pattern:
    """The text up to the stop, and the stop."""
    return scan_until(stop, escape) * lift(stop) ** -1


def span(start: Any, stop: Any, escape: Optional[str] = None) -> Pattern:
    """A span from the start to the stop, both included; the stop is optional at the end of the text."""
    return lift(start) * scan_to(stop, escape)


def match_until(stop: Any, pattern: Any) -> Pattern:
    """Repeats the pattern until the stop, which is not consumed by the repetition."""
    stop_pattern = lift(stop)
    return ((-stop_pattern * lift(pattern)) ** 0) * (~stop_pattern + EOS)


def _find_strings(text: str, pos: int, escape: Optional[str], *matches: str) -> int:
    """The position of the first of the matches that is not escaped, from pos (or the end of the text)."""
    start: Optional[int] = None
    for match in matches:
        search = pos
        while search is not None:
            found = text.find(match, search)
            if found < 0:
                break
            if not escape or text[max(0, found - len(escape)):found] != escape:
                start = found if start is None else min(found, start)
                break
            search = found + len(match)
    return start if start is not None else len(text)


def scan_until_capture(name: str, escape: Optional[str], *halts: str) -> Pattern:
    """The text up to the delimiter of the group ``name`` (or one of the halts), skipping escaped delimiters."""
    pattern: Pattern = Constant(escape) * BackReference(name)
    for halt in halts:
        pattern = pattern * Constant(halt)
    return MatchTime(pattern, _find_strings)


def _paired_end(text: str, pos: int, delimiter: str, escape: Optional[str] = None) -> int:
    """The position after the closing delimiter, which the escape may hide; the end of the text if there is none."""
    while pos < len(text):
        start = text.find(delimiter, pos)
        if start < 0:
            return len(text)
        end = start + len(delimiter)
        if not (escape and text[max(0, start - len(escape)):start] == escape):
            return end
        pos = end
    return len(text)


def paired(pattern: Any, escape: Optional[str] = None, pair_style: Optional[str] = None,
           content_style: Optional[str] = None) -> Pattern:
    """A delimited span: with styles, the delimiters and the content get their own tokens."""
    if pair_style is not None:
        return sequence(
            capture(pair_style, Cg(lift(pattern), "_pair_del")),
            capture(content_style, scan_until_capture("_pair_del", escape)),
            capture(pair_style, lift(pattern)),
        )
    delimiter = lift(pattern)
    if escape is not None:
        delimiter = C(delimiter) * Cc(escape)
    return MatchTime(delimiter, _paired_end)


def _skip_if_next(text: str, pos: int, token: str) -> Optional[int]:
    return pos + len(token) if text.startswith(token, pos) else None


def match_back(name: str) -> Pattern:
    """The text of the group ``name`` again, at the position (a back reference)."""
    return MatchTime(BackReference(name), _skip_if_next)


def _match_if_equal(text: str, pos: int, value1: Any, value2: Any) -> Optional[int]:
    return pos if value1 == value2 else None


def back_was(name: str, value: Any) -> Pattern:
    """Matches where the group ``name`` has the value."""
    return MatchTime(BackReference(name) * Constant(value), _match_if_equal)


def _last_token_matched(text: str, pos: int, pattern: Any) -> Optional[int]:
    """Matches when the last token before the position (skipping blanks) matches the pattern."""
    p = pos - 1
    while p >= 0 and text[p] in " \t":
        p -= 1
    if p < 0:
        return pos
    end = p + 1
    p -= 1
    while p >= 0 and text[p] not in " \t":
        p -= 1
    token = text[p + 1:end]
    return pos if pattern.match(Subject(token), 0, []) >= 0 else None


def last_token_matches(pattern: Pattern) -> Pattern:
    """Matches where the token before the position matches the pattern."""
    return MatchTime(Constant(pattern), _last_token_matched)


def lenient(pattern: Any) -> Pattern:
    """The pattern, or else what a lexer does not know: a line of blanks, a run of blanks, a word (without a capture) and
    any one character. Lexers see the text this way: unknown text gets no colour and matching goes on after it."""
    return any_of(
        pattern,
        capture("whitespace", S(" \t") ** 0 * eol),
        capture("whitespace", S(" \t") ** 1),
        alpha ** 1,
        ANY,
    )


def _cur_line_indent(text: str, pos: int) -> int:
    """The indentation of the line at pos, counted backwards from pos as lpeg_lexer counts it."""
    ws = 0
    index = pos
    while index >= 0:
        char = text[index]
        if index != pos and char in "\r\n":
            return ws
        if char.isspace():
            ws += 1
        else:
            ws = 0
        index -= 1
    return ws


def _indented_block_end(text: str, pos: int, *_: Any) -> int:
    """The start of the first line after pos that is not indented deeper than the line of the indicator at pos - 1."""
    indent = _cur_line_indent(text, pos - 1)
    search = re.compile(r"(?:\r\n|[\n\r\x0b\x0c\x85  ])()\s{0,%d}\S" % indent)
    found = search.search(text, pos)
    return found.start(1) if found else len(text)


def scan_through_indented() -> Pattern:
    """The block that follows an indicator: the lines indented deeper than the indicator's line."""
    return MatchTime(P(True), _indented_block_end)


# the line break after the blanks that open a sub-lexed text: the text it lexes starts after it (Howl's sub_lex)
_LEADING_LINE = re.compile(r"[ \t]*(?:\r\n|\n|\r)")


def _lexed_region(sub_lexer: Any, end: int, sub_text: str) -> Any:
    """The tokens of the sub text, which ends at end, from a lexer of its own: they are shifted to their place in the
    text. The result is (end, tokens...), the values of a match-time capture."""
    start = end - len(sub_text)
    leading = _LEADING_LINE.match(sub_text)
    if leading:
        start += leading.end()
        sub_text = sub_text[leading.end():]
    return (end,) + tuple(Token(token.kind, token.start + start, token.end + start)
                          for token in sub_lexer.tokens(sub_text))


def sub_lex(sub_lexer: Any, stop: Any) -> Pattern:
    """The text up to the stop, lexed by the sub lexer as a text of its own (Howl's sub_lex)."""
    return MatchTime(scan_until(stop), lambda text, end, sub_text: _lexed_region(sub_lexer, end, sub_text))


def sub_lex_by_inline(base_style: str, match: Any, pattern: Any) -> Pattern:
    """The text the match covers, lexed by the pattern as a text of its own (Howl's sub_lex_by_inline). The tokens of the
    pattern are the colours of the text; base_style is Howl's name for the region and colours nothing."""
    sub_lexer = lexer(pattern)
    return MatchTime(lift(match), lambda text, end, sub_text: _lexed_region(sub_lexer, end, sub_text))


def sub_lex_match_time(sub_lexer: Any, match_time: Any) -> Pattern:
    """The text the match-time pattern covers, lexed by the sub lexer as a text of its own (Howl's sub_lex_match_time)."""
    return MatchTime(C(lift(match_time)), lambda text, end, sub_text: _lexed_region(sub_lexer, end, sub_text))


def _named_region(resolve: Callable[[str], Any], name: str, style: str, end: int, sub_text: str) -> Any:
    """The mode name before the sub text is a token of the style. The sub text is lexed by the lexer that resolve gives for
    the name, and is embedded text when there is none (Howl's pattern_sub_lex_capture)."""
    text_start = end - len(sub_text)
    name_token = Token(style, text_start - len(name), text_start)
    leading = _LEADING_LINE.match(sub_text)
    start = text_start + leading.end() if leading else text_start
    body = sub_text[leading.end():] if leading else sub_text
    sub_lexer = resolve(name)
    if sub_lexer is None:
        return (end, name_token, Token("embedded", start, end))
    return (end, name_token) + tuple(Token(token.kind, token.start + start, token.end + start)
                                     for token in sub_lexer.tokens(body))


def sub_lex_by_pattern(mode: Any, mode_style: str, stop: Any, resolve: Callable[[str], Any]) -> Pattern:
    """A mode name, then the text up to the stop, which the lexer of that mode lexes (Howl's sub_lex_by_pattern). The name is
    a token of mode_style; resolve gives the lexer of a mode name, or None."""
    return MatchTime(C(lift(mode)) * Cc(mode_style) * C(scan_until(stop)),
                     lambda text, end, name, style, sub_text: _named_region(resolve, name, style, end, sub_text))


def sub_lex_by_pattern_match_time(mode: Any, mode_style: str, match_time: Any, resolve: Callable[[str], Any]) -> Pattern:
    """A mode name, then the text the match-time pattern covers, lexed as sub_lex_by_pattern lexes it (Howl's
    sub_lex_by_pattern_match_time)."""
    return MatchTime(C(lift(mode)) * Cc(mode_style) * C(lift(match_time)),
                     lambda text, end, name, style, sub_text: _named_region(resolve, name, style, end, sub_text))


def compose(base: Any, overlay: Any) -> Pattern:
    """The overlay, else the rules of the base lexer (Howl's compose): the rules of the overlay come first."""
    return any_of(overlay, base.pattern if isinstance(base, Lexer) else base)


class Lexer:
    """A lexer: its pattern of captures as a tokenizer."""

    def __init__(self, pattern: Any) -> None:
        self.pattern = lift(pattern)
        self._lenient = lenient(self.pattern)

    def tokens(self, text: str) -> List[Token]:
        """The tokens of the text in order. Whitespace is not a token: the editor shows it in the default colour."""
        found = run(self._lenient, text)
        return [item for item in found if isinstance(item, Token) and item.kind != "whitespace" and item.end > item.start]


class LazyLexer:
    """A lexer that is looked up when it is used: a language that sub-lexes itself (Howl's sub_lex by the name of the mode,
    which is the lexer itself) refers to itself through one."""

    def __init__(self, lexer_of: Callable[[], Any]) -> None:
        self._lexer_of = lexer_of

    def tokens(self, text: str) -> List[Token]:
        return self._lexer_of().tokens(text)


def lexer(definition: Any) -> Lexer:
    """A lexer for a pattern of captures."""
    return Lexer(definition)
