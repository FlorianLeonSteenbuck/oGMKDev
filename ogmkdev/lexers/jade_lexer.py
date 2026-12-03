"""Jade, ported from Howl's lexer (howl/bundles/jade/jade_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The elements with their ids, classes and attributes, the text blocks and the lines of JavaScript that are evaluated; the
JavaScript is lexed by the JavaScript lexer.
"""

from typing import List

from .dsl import alpha, any_of, capture, digit, eol, lexer, line_start, scan_through_indented, sequence, space, span, sub_lex
from .howl_javascript_lexer import GRAMMAR as JAVASCRIPT_GRAMMAR
from .peg import P, S, Token

dq_string = capture("string", span('"', '"', "\\"))
blank_plus = capture("whitespace", space ** 1)
blank = capture("whitespace", space ** 0)
ident = alpha ** 1 * any_of(digit, alpha) ** 0

indented_text_block = capture("operator", P(".")) * capture("default", scan_through_indented())
js_eval_to_eol = capture("operator", P("!") ** -1 * P("=")) * blank * sub_lex(JAVASCRIPT_GRAMMAR, eol)

element_id = capture("jade_id", P("#") * ident)
clz = capture("class", P(".") * ident)

attribute = sequence(
    blank,
    capture("key", alpha ** 1 * any_of(digit, alpha, S("_-")) ** 0),
    blank,
    capture("operator", P("=")),
    blank,
    dq_string,
)
attr_delimiter = any_of(
    blank_plus,
    sequence(blank, capture("operator", P(",")), blank),
)
attributes = sequence(
    capture("operator", P("(")),
    sequence(attribute, sequence(attr_delimiter, attribute) ** 0) ** 0,
    capture("operator", P(")")) ** -1,
)

element = sequence(
    line_start,
    blank,
    capture("jade_element", ident),
    any_of(element_id, clz) ** -1,
    attributes ** -1,
    any_of(indented_text_block, js_eval_to_eol) ** -1,
)

operator = sequence(line_start, blank, capture("operator", S("|=")))

GRAMMAR = lexer(any_of(element, line_start * blank * js_eval_to_eol, operator))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Jade text, in order."""
    return GRAMMAR.tokens(source)
