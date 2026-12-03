"""JavaScript as Howl colours it, ported from Howl's lexer (howl/bundles/javascript/javascript_lexer.moon, MIT, see
THIRD_PARTY_NOTICES.md).

This is Howl's own lexer on the helpers of :mod:`ogmkdev.lexers.dsl`, with Howl's style names. The JavaScript mode itself
is coloured by :mod:`ogmkdev.lexers.ecmascript_lexer`; this lexer is the JavaScript that Howl's lexers embed (the
backquoted code of CoffeeScript, the scripts of HTML).
"""

from typing import Any, Dict, List

from .dsl import (ANY, EOS, B, alpha, any_of, blank, capture, digit, eol, float_number, hexadecimal, lexer, Rule,
                  scan_to, scan_until, sequence, space, span, upper, word)
from .peg import P, S, Token

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0
ws = capture("whitespace", blank)
identifier = capture("identifier", ident)

keyword = capture("keyword", -B(".") * word(
    "async", "await", "break", "case", "catch", "class", "const", "continue",
    "debugger", "default", "delete", "do", "else", "export", "extends",
    "finally", "from", "for", "function", "if", "import", "in", "instanceof",
    "let", "new", "of", "return", "super", "switch", "throw", "try",
    "typeof", "var", "void", "while", "with", "yield",
))
operator = capture("operator", S("+-*/%=<>&^|!(){}[].,?:;"))
comment = capture("comment", any_of(P("//") * scan_until(eol), span("/*", "*/")))
number = capture("number", any_of(float_number, hexadecimal, digit ** 1, word("Nan", "Infinity")))
special = capture("special", word("undefined", "null", "true", "false"))

str_p = any_of(span('"', '"', "\\"), span("'", "'", "\\"))
string_token = capture("string", str_p)
type_token = capture("type", upper ** 1 * (alpha + digit + "_") ** 0)
key = capture("key", any_of(str_p, ident) * ":")

regex = sequence(
    capture("regex", sequence("/", scan_to(any_of("/", eol), "\\"), B("/"))),
    capture("operator", S("gimuy") ** 1) ** 0,
    # a slash that ends an operand is a division: the regular expression is not followed by one
    ~sequence(blank ** 0, any_of(S(",;.)"), EOS)),
)

classdef = capture("keyword", "class") * ws * capture("type_def", ident)

fdecl = any_of(
    capture("keyword", "function") * (ws ** 0 * capture("operator", "*")) ** 0 * ws ** 1 * capture("fdecl", ident),
    sequence(
        -B(alpha),
        capture("fdecl", ident),
        ws ** 0,
        capture("operator", "="),
        ws ** 0,
        any_of(
            capture("keyword", "new") * ws ** 1 * capture("type", "Function"),
            capture("keyword", "function") * ~(blank ** 0 * (capture("operator", "*") * blank ** 0) ** 0 * "("),
        ),
    ),
)

member = sequence(
    capture("member", word("this")),
    (capture("operator", P(".")) * capture("member", ident)) ** 0,
)

rules: Dict[str, Any] = {}

rules["all"] = any_of(
    comment, key, Rule(rules, "template"), string_token, regex, classdef, fdecl, member, keyword, special, operator,
    number, type_token, identifier,
)
rules["template"] = sequence(
    capture("special", ident ** -1),
    capture("string", "`"),
    Rule(rules, "template_chunk"),
)
rules["template_chunk"] = sequence(
    capture("string", scan_until(P("`") + "${", "\\")),
    any_of(
        capture("string", "`"),
        EOS,
        sequence(any_of(Rule(rules, "template_interpolation"), capture("string", ANY)), Rule(rules, "template_chunk")),
    ),
)
rules["template_interpolation"] = sequence(
    capture("operator", "${"),
    ((capture("string", space + eol) + Rule(rules, "all") + ANY) - "}") ** 0,
    capture("operator", "}"),
)

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a JavaScript text, coloured as Howl colours it, in order."""
    return GRAMMAR.tokens(source)
