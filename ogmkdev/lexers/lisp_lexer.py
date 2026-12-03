"""Lisp, ported from Howl's lexer (howl/bundles/lisp/lisp_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import alpha, any_of, capture, complement, digit, eol, lexer, span, space, word
from .peg import P, S, Token

comment = capture("comment", span(";", eol))
operator = capture("operator", S("/.%^#,(){}[]"))
dq_string = capture("string", span('"', '"', P("\\")))
number = capture("number", digit ** 1 * alpha ** -1)

delimiter = any_of(space, S("/.,(){}[]^#"))
name = complement(delimiter) ** 1
identifier = capture("identifier", name)
keyword = capture("constant", P(":") * P(":") ** 0 * name)

fcall = capture("operator", P("(")) * capture("function", complement(delimiter)) ** 1
specials = capture("special", word("true", "false")) * ~(delimiter ** 1)

GRAMMAR = lexer(any_of(
    dq_string,
    comment,
    number,
    fcall,
    keyword,
    specials,
    identifier,
    operator,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Lisp text, in order."""
    return GRAMMAR.tokens(source)
