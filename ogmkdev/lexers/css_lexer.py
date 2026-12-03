"""CSS, ported from Howl's lexer (howl/bundles/css/css_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names
(css_selector, css_property, ...), which the Howl themes resolve to colours.
"""

from typing import List

from .dsl import alnum, alpha, any_of, capture, complement, digit, eol, lexer, span, space
from .peg import P, R, S, Token

blank = capture("whitespace", S(" \t") ** 1)
operator = capture("operator", S(">{},():"))
name = alpha * (alnum + S("_-")) ** 0

comment = capture("comment", span("/*", "*/"))

unit = capture("css_unit", any_of("%", "in", "cm", "mm", "em", "ex", "pt", "pc", "px"))

integer = S("+-") ** -1 * digit ** 1
real = S("+-") ** -1 * digit ** 0 * P(".") ** -1 * digit ** 1
num = capture("number", integer + real) * unit ** -1
color = capture("css_color", P("#") * R("af", "AF", "09") ** 0)

dq_string = capture("string", span('"', '"', "\\"))
sq_string = capture("string", span("'", "'", "\\"))
string = any_of(dq_string, sq_string)

property_ = capture("css_property", (alpha + "-") ** 1) * blank ** 0 * capture("operator", ":")
value_identifier = any_of(S("-:."), alpha) ** 1
named_parameter = capture("key", name) * blank ** 0 * capture("operator", S("*^=") ** 1)
func_value = any_of(alpha, S("-:.")) ** 1 * "(" * complement(")") ** 1 * ")"

decl_value = any_of(
    comment,
    num,
    color,
    blank,
    named_parameter,
    func_value,
    value_identifier,
    string,
    capture("operator", S("!")),
    complement(S(" \t;{},")) ** 1,
)
declaration = property_ * space ** 0 * (decl_value ** 0 + blank) * any_of(
    capture("operator", ";"),
    space ** 0 * capture("operator", "}"),
    eol,
)

at_rule = capture("css_at", P("@") * name) * (blank * dq_string) ** -1
pseudo = capture("css_pseudo", P(":") * name)
attr_spec = (capture("operator", "[")
             * any_of(named_parameter, blank, dq_string, capture("key", name)) ** 0
             * capture("operator", "]"))
selector = capture("css_selector", any_of(S(".#") ** -1 * name, P("*")))

GRAMMAR = lexer(any_of(
    comment,
    pseudo,
    declaration,
    at_rule,
    attr_spec,
    selector,
    operator,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a CSS text, in order."""
    return GRAMMAR.tokens(source)
