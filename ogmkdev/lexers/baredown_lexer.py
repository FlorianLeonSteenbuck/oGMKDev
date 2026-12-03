"""BareDown, as the Howl editor colours its markup, ported from Howl's lexer (howl/bundles/baredown/baredown_lexer.moon).

A line of BareDown starts with a block marker (a heading, a bullet, an ordered item, a quote), a rule, a comment or a fenced
block; the spans of a line are bold, italic, code and links. The token kinds are Howl's style names.
"""

from typing import List

from .dsl import ANY, EOS, any_of, blank, capture, eol, lexer, line_start, scan_until, sequence
from .peg import P, S, Token


def _span_pair(start: str, stop: str):
    """A span on one line: from the start to the stop, or to the end of the line."""
    return P(start) * scan_until(any_of(P(stop), eol)) * P(stop)


bold = capture("bold", _span_pair("**", "**"))
italic = capture("italic", _span_pair("//", "//"))
code = capture("code", _span_pair("|", "|"))
link = capture("link", P("[[") * scan_until(any_of(P("]]"), eol)) * P("]]"))
inline = any_of(bold, italic, code, link)


def _text(style: str):
    """The text between the spans of a line, in one style."""
    return capture(style, (-inline * (ANY - eol)) ** 1)


def _block(marker, marker_style: str, text_style: str):
    """A line that starts with a block marker: the marker, then the text with its spans."""
    return line_start * capture(marker_style, marker) * (inline + _text(text_style)) ** 0


fenced = sequence(
    line_start,
    capture("fence", P("~~~") * scan_until(eol)),
    capture("code", scan_until(any_of(line_start * P("~~~"), EOS))),
    (line_start * capture("fence", P("~~~") * scan_until(eol))) ** -1,
)
rule = line_start * capture("rule", P("----") * S("-") ** 0 * blank ** 0) * ~(eol + EOS)
comment = line_start * capture("comment", P("%%") * (ANY - eol) ** 0)
heading = _block(P("=") ** 1 * ~blank, "marker", "heading")
bullet = _block(P("-") * ~blank, "marker", "bullet")
ordered = _block(P("+") * ~blank, "marker", "ordered")
quote = _block(P(">"), "marker", "quote")

GRAMMAR = lexer(any_of(fenced, rule, comment, heading, bullet, ordered, quote, inline))


def tokenize(source: str) -> List[Token]:
    """The tokens of a BareDown text, in order."""
    return GRAMMAR.tokens(source)
