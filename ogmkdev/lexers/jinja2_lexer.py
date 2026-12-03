"""Jinja2 templates, ported from Howl's lexer (howl/bundles/jinja2/jinja2_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The Jinja2 tags are Howl's own rules, composed with the lexer of the base language: html unless the file name names
another one, as Howl's jinja2 mode does (its compose finds the base by the mode name).
"""

from typing import Any, Dict, List

from . import modes
from .dsl import (ANY, alnum, alpha, any_of, blank, capture, compose, digit, float_number, hexadecimal, lexer, octal,
                  scan_to, scan_until, sequence, sub_lex_by_inline, word)
from .peg import P, S, Token

ws_p = blank ** 1
letter_or_underscore = alpha + P("_")
alnum_or_underscore = alnum + P("_")
ident_p = letter_or_underscore * alnum_or_underscore ** 0

num_p = any_of(float_number, hexadecimal, octal, digit ** 1)

esc_char = P("\\") * ANY
sgl_str_content = (ANY - S("'")) + esc_char
dbl_str_content = (ANY - S('"')) + esc_char
sgl_str_p = sequence(P("'"), sgl_str_content ** 0, P("'"))
dbl_str_p = sequence(P('"'), dbl_str_content ** 0, P('"'))
str_p = sgl_str_p + dbl_str_p

op_p = any_of(
    "**", "//", "==", "!=", "<=", ">=", "=>", "+", "-", "*",
    "/", "%", "<", ">", "&", "|", "(", ")", "[", "]", ".",
    ",", ":", "=", "~",
)

keyword_operators = capture("operator", word("and", "or", "not", "in", "is"))
keyword_literals = capture("constant", word("True", "False", "None"))
keyword_keywords = capture("keyword", word("if", "else", "elif", "endif", "for", "endfor"))

variable_capture = capture("variable", ident_p)

jinja_internal = any_of(
    capture("whitespace", ws_p),
    capture("string", str_p),
    capture("number", num_p),
    keyword_operators,
    keyword_literals,
    keyword_keywords,
    variable_capture,
    capture("operator", op_p),
)

jinja_expression_rule = sequence(
    capture("operator", P("{{")),
    sub_lex_by_inline("embedded", scan_until("}}"), jinja_internal),
    capture("operator", P("}}")),
)

jinja_statement_rule = sequence(
    capture("operator", P("{%")),
    sub_lex_by_inline("embedded", scan_until("%}"), jinja_internal),
    capture("operator", P("%}")),
)

jinja_comment_rule = capture("comment", sequence(
    P("{#"),
    scan_to("#}"),  # scan_to is simpler for comments
    P("#}"),
))

jinja_overlay_pattern = any_of(jinja_expression_rule, jinja_statement_rule, jinja_comment_rule)

_GRAMMARS: Dict[str, Any] = {}


def grammar_for(base: str) -> Any:
    """The template on the lexer of the base language: the Jinja2 tags first, then the base's rules. A base that is not
    ported gives the tags alone."""
    if base not in _GRAMMARS:
        base_lexer = modes.lexer_for_mode(base)
        _GRAMMARS[base] = lexer(compose(base_lexer, jinja_overlay_pattern) if base_lexer else jinja_overlay_pattern)
    return _GRAMMARS[base]


def tokenize(source: str, dialect: Any = None) -> List[Token]:
    """The tokens of a Jinja2 template, in order. The dialect is the base language, html by default."""
    return grammar_for(dialect or "html").tokens(source)
