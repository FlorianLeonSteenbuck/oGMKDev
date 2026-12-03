"""YAML, ported from Howl's lexer (howl/bundles/yaml/yaml_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import alnum, alpha, any_of, capture, digit, eol, lexer, scan_through_indented, span, space
from .peg import B, P, S, Token

comment = capture("comment", span("#", eol))
directive = capture("preproc", span("---", eol))
delimiter = capture("special", P("...")) * eol
operator = capture("operator", S("-:&*?!(){}[]"))
key = capture("key", alpha * (alnum + S("-_")) ** 0) * ~(space ** 0 * P(":") * space ** 1)
dq_string = capture("string", span('"', '"', "\\"))
sq_string = capture("string", span("'", "'"))
string = any_of(dq_string, sq_string)
number = B(space ** 1) * capture("number", digit * (digit + P(".")) ** 0) * ~(space ** 1)
block_scalars = capture("string", S(">|") * scan_through_indented())

GRAMMAR = lexer(any_of(
    string,
    directive,
    delimiter,
    comment,
    key,
    number,
    block_scalars,
    operator,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a YAML text, in order."""
    return GRAMMAR.tokens(source)
