"""HAML, ported from Howl's lexer (howl/bundles/haml/haml_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The elements, classes and ids, the attributes in braces and parentheses, the Ruby lines and interpolations, the filters and
the doctype. The Ruby is lexed by the Ruby lexer; a filter is lexed by the lexer of the mode its name gives, as Howl does.
"""

from typing import List

from .dsl import (ANY, alnum, alpha, any_of, capture, complement, eol, lexer, scan_through_indented, sequence, space, span,
                  sub_lex, sub_lex_by_pattern_match_time)
from .modes import lexer_for_mode
from .peg import B, P, S, Token
from .ruby_lexer import GRAMMAR as RUBY_GRAMMAR

blank = capture("whitespace", space ** 1)
operator = capture("operator", S(",=>-"))
name = alpha * (alnum + S("_-")) ** 0

ruby_interpolation = capture("operator", P("#{")) * sub_lex(RUBY_GRAMMAR, "}") * capture("operator", P("}"))
dq_string = sequence(
    capture("string", P('"')),
    any_of(ruby_interpolation, capture("string", any_of(P('\\"'), complement(P('"'))))) ** 0,
    capture("string", P('"')),
)
sq_string = capture("string", span("'", "'"))
string = any_of(dq_string, sq_string)
instance_var = capture("member", P("@") * name)
ruby_key = capture("key", any_of(P(":") * name, name * P(":")))

attributes_halt = ~S("%.#")
hash_attributes = any_of(
    ruby_key, blank, operator, string, instance_var, complement(S(",}")) ** 1, complement(P("}") + attributes_halt),
)
hash_attribute_list = (
    capture("operator", P("{")) * hash_attributes ** 0 * (capture("operator", P("}")) + attributes_halt)
)
html_key = capture("key", (name + P(":")) ** 1) * capture("operator", P("="))
html_attributes = any_of(
    html_key, blank, operator, string, instance_var, complement(P(")") + attributes_halt),
)
html_attribute_list = (
    capture("operator", P("(")) * html_attributes ** 0 * (capture("operator", P(")")) + attributes_halt)
)
attributes = any_of(hash_attribute_list, html_attribute_list)
object_ref = (
    capture("operator", P("[")) * any_of(ruby_key, instance_var, blank, operator, complement(P("]"))) ** 0
    * capture("operator", P("]"))
)

ruby_start = capture("operator", S("&!") ** 0 * S("-="))
ruby_finish = eol - B(",")
ruby = ruby_start * blank * sub_lex(RUBY_GRAMMAR, ruby_finish)
escape = capture("operator", P("\\")) * (capture("default", ANY) - eol)
comment = capture("comment", any_of(P("/"), P("-#")) * scan_through_indented())
doctype = capture("haml_doctype", span("!!!", eol))
element = sequence(
    capture("haml_element", P("%") * name),
    (attributes + object_ref) ** -1,
    capture("haml_element", S("/<>")) ** -1,
)
classes = capture("class", P(".") * name) * attributes ** -1
element_id = capture("haml_id", P("#") * name) * attributes ** -1
filter_ = sequence(
    capture("preproc", P(":")),
    sub_lex_by_pattern_match_time(name, "operator", scan_through_indented(), lexer_for_mode),
)

GRAMMAR = lexer(any_of(
    escape, element, classes, element_id, comment, ruby, ruby_interpolation, filter_, operator, doctype,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a HAML text, in order."""
    return GRAMMAR.tokens(source)
