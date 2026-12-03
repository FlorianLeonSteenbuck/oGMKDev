"""Lua, ported from Howl's lexer (howl/bundles/lua/lua_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The C declarations of ffi.cdef are lexed by the C lexer, as Howl does.
"""

from typing import List

from .c_lexer import GRAMMAR as C_GRAMMAR
from .dsl import (alpha, any_of, blank, capture, digit, eol, lexer, line_start, lower, match_back, scan_to, scan_until,
                  sequence, span, sub_lex, upper, word, xdigit)
from .peg import Cg, P, S, Token

keyword = capture("keyword", word(
    "and", "break", "do", "elseif", "else", "end",
    "false", "for", "function", "goto", "if", "in",
    "local", "nil", "not", "or", "repeat", "return",
    "then", "true", "until", "while",
))

# a long bracket: [==[ ... ]==] with as many equal signs as the opening one
bracket_quote_lvl_start = P("[") * Cg(P("=") ** 0, "lvl") * P("[")
bracket_quote_lvl_end = P("]") * match_back("lvl") * P("]")
bracket_quote = bracket_quote_lvl_start * scan_to(bracket_quote_lvl_end) ** -1

comment = capture("comment", P("--") * any_of(bracket_quote, scan_until(eol)))

sq_string = span("'", "'", "\\")
dq_string = span('"', '"', P("\\"))

string = capture("string", any_of(sq_string, dq_string, bracket_quote))

operator = capture("operator", S("+-*!/%^#~=<>;:,.(){}[]"))

hexadecimal_number = P("0") * S("xX") * xdigit ** 1 * (P(".") * xdigit ** 1) ** 0 * (S("pP") * S("-+") ** 0 * xdigit ** 1) ** 0
float_local = digit ** 0 * P(".") * digit ** 1
number = capture("number", any_of(
    hexadecimal_number * any_of("LL", "ll", "ULL", "ull") ** -1,
    digit ** 1 * any_of("LL", "ll", "ULL", "ull"),
    (float_local + digit ** 1) * (S("eE") * P("-") ** 0 * digit ** 1) ** 0,
))

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0
identifier = capture("identifier", ident)
constant = capture("constant", upper ** 1 * any_of(upper, "_", digit) ** 0 * any_of(eol, -~lower))

special = capture("special", any_of("true", "false", "nil", P("_") * upper ** 1))

ws = capture("whitespace", blank ** 0)

fdecl = any_of(
    sequence(
        capture("keyword", "function"),
        capture("whitespace", blank ** 1),
        capture("fdecl", ident * (S(":.") * ident) ** -1),
    ),
    sequence(
        capture("fdecl", ident),
        ws,
        capture("operator", "="),
        ws,
        capture("keyword", "function"),
        -~any_of(digit, alpha),
    ),
)

# ffi.cdef followed by the C declarations in a long string or a quoted string: the C lexer colours them
cdef = sequence(
    any_of(
        sequence(capture("identifier", "ffi"), capture("operator", ".")),
        line_start,
    ),
    capture("identifier", "cdef"),
    capture("operator", "(") ** -1,
    ws,
    any_of(
        sequence(
            capture("string", bracket_quote_lvl_start),
            sub_lex(C_GRAMMAR, bracket_quote_lvl_end),
            capture("string", bracket_quote_lvl_end) ** -1,
        ),
        sequence(
            capture("string", '"'),
            sub_lex(C_GRAMMAR, '"'),
            capture("string", '"') ** -1,
        ),
        sequence(
            capture("string", "'"),
            sub_lex(C_GRAMMAR, "'"),
            capture("string", "'") ** -1,
        ),
    ),
)

GRAMMAR = lexer(any_of(number, string, comment, operator, special, fdecl, keyword, cdef, constant, identifier))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Lua text, in order."""
    return GRAMMAR.tokens(source)
