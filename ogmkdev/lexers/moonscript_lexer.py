"""MoonScript, ported from Howl's lexer (howl/bundles/moonscript/moonscript_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The C declarations of ffi.cdef are lexed by the C lexer, as Howl does. The rules that refer to each other are kept in
a dictionary, as the grammar of Howl's lexer.
"""

from typing import Any, Dict, List

from .c_lexer import GRAMMAR as C_GRAMMAR
from .dsl import (ANY, alpha, any_of, blank, capture, digit, eol, lexer, Rule, scan_to, scan_until, sequence, span, sub_lex,
                  upper, word, xdigit)
from .peg import P, S, Token

keyword = capture("keyword", word(
    "return", "break", "local", "for", "while", "if", "elseif", "else", "then",
    "export", "import", "from", "with", "in", "and", "or", "not", "class",
    "extends", "super", "do", "using", "switch", "when", "unless", "continue",
))

comment = capture("comment", P("--") * scan_until(eol))

hexadecimal_number = P("0") * S("xX") * xdigit ** 1 * (P(".") * xdigit ** 1) ** 0 * (S("pP") * S("-+") ** 0 * xdigit ** 1) ** 0
float_local = digit ** 0 * P(".") * digit ** 1
number = capture("number", any_of(
    hexadecimal_number * any_of("LL", "ll", "ULL", "ull") ** -1,
    digit ** 1 * any_of("LL", "ll", "ULL", "ull"),
    (float_local + digit ** 1) * (S("eE") * P("-") ** 0 * digit ** 1) ** 0,
))

operator = capture("operator", any_of(S("+-*!\\/%^#=<>;:,.(){}[]"), any_of("~=", "or=", "and=")))

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0
identifier = capture("identifier", ident)
member = capture("member", (P("@") + P("self.")) * ident ** 0)
special = capture("special", word("true", "false", "nil"))
type_name = capture("type", upper ** 1 * (alpha + digit + "_") ** 0)
type_def = sequence(
    capture("keyword", "class"),
    capture("whitespace", blank ** 1),
    capture("type_def", upper ** 1 * (alpha + digit + "_") ** 0),
)
lua_keywords = capture("error", word("function", "goto", "end"))

sq_string = span("'", "'", "\\")
# a key's double quoted string is a plain span, as in Howl (the grammar's dq_string, which holds interpolations, is below)
dq_span = span('"', '"', P("\\"))
long_string = span("[[", "]]", "\\")

key = capture("key", any_of(
    P(":") * ident,
    ident * P(":"),
    (sq_string + dq_span) * P(":"),
))

ws = capture("whitespace", blank ** 0)

cdef = sequence(
    capture("identifier", "ffi"),
    capture("operator", "."),
    capture("identifier", "cdef"),
    ws,
    any_of(
        sequence(capture("string", "[["), sub_lex(C_GRAMMAR, "]]"), capture("string", "]]") ** -1),
        sequence(capture("string", '"'), sub_lex(C_GRAMMAR, '"'), capture("string", '"') ** -1),
        sequence(capture("string", "'"), sub_lex(C_GRAMMAR, "'"), capture("string", "'") ** -1),
    ),
)

# the rules by name: the rules refer to each other
rules: Dict[str, Any] = {}

rules["all"] = any_of(
    number, key, Rule(rules, "string"), comment, operator, special, type_def, keyword, member, type_name, lua_keywords,
    Rule(rules, "fdecl"), cdef, identifier,
)
rules["string"] = any_of(capture("string", any_of(sq_string, long_string)), Rule(rules, "dq_string"))
# the code of an interpolation in a double quoted string, up to its closing brace, is lexed as code again
rules["interpolation"] = (
    ~P("#") * (-P("}") * (Rule(rules, "all") + ANY)) ** 1
    * capture("operator", "}") * Rule(rules, "dq_string_chunk")
)
rules["dq_string_chunk"] = (
    capture("string", scan_to(P('"') + ~P("#{"), P("\\"))) * Rule(rules, "interpolation") ** 0
)
rules["dq_string"] = capture("string", P('"')) * Rule(rules, "dq_string_chunk")
rules["fdecl"] = sequence(
    capture("fdecl", ident),
    ws,
    capture("operator", "="),
    ws,
    sequence(
        capture("operator", "("),
        any_of(
            -~P(")") * operator,
            special,
            identifier,
            capture("whitespace", blank ** 1),
            number,
            Rule(rules, "string"),
        ) ** 0,
        capture("operator", ")"),
        ws,
    ) ** 0,
    capture("operator", any_of("->", "=>")),
)

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a MoonScript text, in order."""
    return GRAMMAR.tokens(source)
