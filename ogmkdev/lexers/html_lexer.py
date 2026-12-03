"""HTML, as Howl colours it, ported from Howl's lexer (howl/bundles/html/html_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The tags, attributes and entities are Howl's own rules on the helpers of :mod:`ogmkdev.lexers.dsl`. The scripts and the
style sheets are lexed by the JavaScript and CSS lexers of their own, as Howl does (sub_lex), up to the closing tag.
"""

from typing import List

from .css_lexer import GRAMMAR as CSS_GRAMMAR
from .dsl import (alpha, any_of, back_was, blank, capture, complement, digit, eol, lexer, scan_until, space, span,
                  sequence, sub_lex)
from .howl_javascript_lexer import GRAMMAR as JAVASCRIPT_GRAMMAR
from .peg import Cg, P, S, Token

ws = capture("whitespace", space ** 1)
operator = capture("operator", S("<>"))
comment = capture("comment", span("<!--", "-->"))

string_token = capture("string", any_of(span('"', '"', "\\"), span("'", "'", "\\")))
char_ref = capture("html_entity", sequence(
    "&",
    any_of(alpha ** 1, P("#") * P("x") ** -1 * digit ** 1),
    ";",
))

dtd = sequence(
    capture("operator", "<!"),
    capture("preproc", alpha ** 1),
    any_of(string_token, ws, capture("key", alpha ** 1)) ** 0,
)

attribute = sequence(
    capture("html_attr", any_of(alpha, S("-_")) ** 1),
    capture("operator", "="),
    string_token ** 0,
)

opening_tag = sequence(
    capture("operator", P("<")),
    capture("html_tag", Cg(complement(space + ">") ** 1, "tagname")),
    any_of(attribute, ws, capture("html_attr", any_of(alpha, S("-_")) ** 1)) ** 0,  # the last: an empty attribute
    capture("operator", ">") ** -1,
)

closing_tag = sequence(
    capture("operator", P("</")),
    capture("html_tag", complement(space + ">") ** 1),
    capture("operator", ">"),
)

cdata = sequence(
    capture("operator", "<"),
    capture("special", "![CDATA["),
    capture("embedded", scan_until("]]>")),
    sequence(capture("special", "]]"), capture("operator", ">")) ** -1,
)

javascript = sequence(
    opening_tag * back_was("tagname", "script"),
    sub_lex(JAVASCRIPT_GRAMMAR, (eol * blank ** 1) ** -1 * "</script"),
)

inline_css = sequence(
    opening_tag * back_was("tagname", "style"),
    sub_lex(CSS_GRAMMAR, (eol * blank ** 1) ** -1 * "</style"),
)

error = capture("error", S("&<>")) * blank ** 1

GRAMMAR = lexer(any_of(
    dtd, comment, cdata, javascript, inline_css, opening_tag, closing_tag, attribute, char_ref, error, operator,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of an HTML text, in order."""
    return GRAMMAR.tokens(source)
