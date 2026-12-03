"""Cucumber (Gherkin feature files), ported from Howl's lexer (howl/bundles/cucumber/cucumber_lexer.moon, MIT, see
THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import alpha, any_of, blank, capture, complement, eol, line_start, lexer, paired, scan_until, sequence, space
from .peg import P, Token

token = capture("keyword", complement(any_of(":", space)) ** 1)

feature = sequence(
    line_start,
    capture("whitespace", blank) ** 0,
    token,
    (capture("whitespace", blank) ** 0 * token) ** -1,
    ":",
    capture("whitespace", blank) ** 0,
    capture("strong", scan_until(eol)),
)

description = sequence(
    line_start,
    capture("whitespace", blank ** -2),
    capture("gherkin_description", alpha * scan_until(eol)),
    capture("whitespace", eol),
)

step = line_start * capture("whitespace", blank ** 4) * capture("gherkin_step", alpha * complement(space) ** 1)
tag = capture("comment", P("@") * complement(space) ** 1)
placeholder = capture("gherkin_placeholder", P("<") * complement(">") ** 1 * ">")
table = capture("table", P("|") * scan_until(blank ** 0 * eol))
string = capture("string", paired('"'))

GRAMMAR = lexer(any_of(
    feature,
    step,
    tag,
    placeholder,
    table,
    description,
    string,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Cucumber text, in order."""
    return GRAMMAR.tokens(source)
