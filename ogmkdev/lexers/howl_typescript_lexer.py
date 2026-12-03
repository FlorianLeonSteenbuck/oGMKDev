"""TypeScript, as Howl colours it, ported from Howl's lexer (howl/bundles/typescript/typescript_lexer.moon, MIT, see
THIRD_PARTY_NOTICES.md).

The keywords, the declarations, the template strings and the regular expressions are Howl's own rules on the helpers of
:mod:`ogmkdev.lexers.dsl`. The TypeScript mode is coloured by :mod:`ogmkdev.lexers.typescript_lexer`, which also serves the
parser; this module is Howl's own TypeScript.
"""

from typing import List

from .dsl import (ANY, EOS, Rule, alpha, any_of, blank, capture, digit, eol, float_number, hexadecimal, lexer, scan_to,
                  scan_until, sequence, space, span, upper, word)
from .peg import B, P, R, S, Token

ident = (alpha + P("_")) ** 1 * (alpha + digit + P("_")) ** 0
ws = capture("whitespace", blank)

KEYWORDS = (
    "async", "await", "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete", "do",
    "else", "export", "extends", "finally", "from", "for", "function", "if", "import", "in", "instanceof", "let", "new",
    "of", "return", "super", "switch", "throw", "try", "typeof", "var", "void", "while", "with", "yield",
    # TypeScript specific keywords
    "declare", "enum", "implements", "interface", "module", "namespace", "package", "private", "protected", "public",
    "static", "type", "get", "set",
)

keyword = capture("keyword", -B(".") * word(*KEYWORDS))
operator = capture("operator", any_of(P("??"), P("?."), S("+-*/%=<>&^|!(){}[].,?:;")))
comment = capture("comment", any_of(P("//") * scan_until(eol), span("/*", "*/")))

binary = sequence(P("0"), S("bB"), S("01") ** 1)
octal = sequence(P("0"), S("oO"), R("07") ** 1)
number = capture("number", any_of(float_number, hexadecimal, binary, octal, digit ** 1, word("Nan", "Infinity")))
special = capture("special", word("undefined", "null", "true", "false", "any", "boolean", "number", "string",
                                  "symbol", "never", "unknown"))

str_p = any_of(span('"', '"', "\\"), span("'", "'", "\\"))
string = capture("string", str_p)
type_name = capture("type", upper ** 1 * (alpha + digit + P("_")) ** 0)
parameter = capture("parameter", any_of(str_p, ident) * P(":"))

regex = sequence(
    capture("regex", sequence(P("/"), scan_to(any_of(P("/"), eol), "\\"), B("/"))),
    capture("operator", S("gimuy") ** 1) ** 0,
)

classdef = sequence(capture("keyword", "class"), ws, capture("type_def", ident))
interfacedef = sequence(capture("keyword", "interface"), ws, capture("type_def", ident))
enumdef = sequence(capture("keyword", "enum"), ws, capture("type_def", ident))

fdecl = any_of(
    sequence(
        capture("keyword", "function"), (ws ** 0 * capture("operator", "*")) ** 0, ws ** 1, capture("fdecl", ident),
    ),
    sequence(
        -B(alpha),
        capture("fdecl", ident),
        ws ** 0,
        capture("operator", "="),
        ws ** 0,
        any_of(
            capture("keyword", "new") * ws ** 1 * capture("type", "Function"),
            capture("keyword", "function") * ~(blank ** 0 * (capture("operator", "*") * blank ** 0) ** 0 * P("(")),
        ),
    ),
)

member = sequence(capture("member", word("this")), (capture("operator", P(".")) * capture("member", ident)) ** 0)
identifier = capture("identifier", ident)

rules: dict = {}
rules["all"] = any_of(
    comment, Rule(rules, "template"), regex, classdef, interfacedef, enumdef, fdecl, member, keyword, special,
    operator, number, parameter, string, type_name, identifier,
)
rules["template"] = sequence(
    capture("special", ident ** -1),
    capture("string", P("`")),
    Rule(rules, "template_chunk"),
)
rules["template_chunk"] = sequence(
    capture("string", scan_until(any_of(P("`"), P("${")), "\\")),
    any_of(
        capture("string", P("`")),
        EOS,
        sequence(
            any_of(Rule(rules, "template_interpolation"), capture("string", ANY)),
            Rule(rules, "template_chunk"),
        ),
    ),
)
rules["template_interpolation"] = sequence(
    capture("operator", P("${")),
    ((capture("string", space + eol) + Rule(rules, "all") + ANY) - P("}")) ** 0,
    capture("operator", P("}")),
)

GRAMMAR = lexer(Rule(rules, "all"))


def tokenize(source: str) -> List[Token]:
    """The tokens of a TypeScript text, in order."""
    return GRAMMAR.tokens(source)
