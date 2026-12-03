"""Dart, ported from Howl's lexer (howl/bundles/dart/dart_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The rules that refer to each other (types, strings with interpolation) are kept in a dictionary, as the grammar of
Howl's lexer.
"""

from typing import Any, Dict, List

from .dsl import (ANY, EOS, B, alpha, any_of, blank, capture, digit, eol, float_number, hexadecimal, lexer, match_back,
                  Rule, scan_until, scan_until_capture, sequence, span, upper, word)
from .peg import Cg, P, S, Token

ident = (alpha + S("_$")) ** 1 * (alpha + digit + S("_$")) ** 0
identifier = capture("identifier", ident)
ws = capture("whitespace", blank)

keyword = capture("keyword", word(
    "assert", "async*", "async", "await", "break", "case", "catch", "class",
    "const", "continue", "default", "do", "else", "enum", "export", "extends", "final",
    "finally", "for", "if", "implements", "import", "in", "is", "new", "on", "rethrow",
    "return", "super", "switch", "sync*", "this", "throw", "try", "var", "while", "with",
    "yield*", "yield",
))
special = capture("special", word(
    "abstract", "as", "covariant", "deferred", "external", "factory", "get", "hide",
    "library", "null", "operator", "part", "set", "static", "show", "typedef",
    "true", "false",
))
operator = capture("operator", S("+-*/%=<>&^|!(){}[]:?;.,~"))
comment = capture("comment", any_of(P("//") * scan_until(eol), span("/*", "*/")))
number = capture("number", any_of(float_number, hexadecimal, digit ** 1, word("Nan", "Infinity")))

raw_multiline_str = any_of(span("'''", "'''", "\\"), span('"""', '"""', "\\"))
raw_str = any_of(span("'", "'", "\\"), span('"', '"', "\\"))
raw_string = capture("special", P("r")) * capture("string", raw_multiline_str + raw_str)
symbol = capture("special", P("#") * ident)

typename = any_of(
    sequence((ident * ".") ** 0, P("_") ** -1, upper ** 1, (alpha + digit + "$_") ** 0),
    word("num", "int", "double", "bool", "dynamic", "void", "String"),
)
basic_type = capture("type", typename)
named_param = capture("key", -B(".") * ident * ":")
classdef = capture("keyword", "class") * ws ** 1 * capture("type_def", ident)
annotation = capture("preproc", P("@") * ident * (P(".") * ident) ** 0)

rules: Dict[str, Any] = {}

generic_type = sequence(
    capture("type", typename),
    capture("operator", "<"),
    Rule(rules, "type"),
    ws ** 0,
    sequence(capture("operator", ","), ws ** 0, Rule(rules, "type"), ws ** 0) ** 0,
    capture("operator", P(">")),
)
fdecl = sequence(
    Rule(rules, "type"),
    ws ** 1,
    capture("fdecl", ident - keyword),
    ws ** 0,
    capture("operator", "("),
)

rules["all"] = any_of(
    comment, named_param, raw_string, Rule(rules, "string"), annotation, symbol, classdef, keyword, fdecl,
    Rule(rules, "type"), special, operator, number, identifier,
)
rules["type"] = generic_type + basic_type
rules["interpolation"] = sequence(
    capture("operator", "$"),
    any_of(
        identifier,
        sequence(
            capture("operator", "{"),
            (-P("}") * (capture("string", blank + eol) + Rule(rules, "all") + ANY)) ** 1,
            capture("operator", "}"),
        ),
    ),
)
rules["string_chunk"] = sequence(
    capture("string", scan_until_capture("quote", "\\", "$")),
    any_of(
        capture("string", match_back("quote")),
        EOS,
        sequence(any_of(Rule(rules, "interpolation"), capture("string", ANY)), Rule(rules, "string_chunk")),
    ),
)
rules["string"] = sequence(
    capture("string", Cg(any_of("'''", '"""', "'", '"'), "quote")),
    Rule(rules, "string_chunk"),
)

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a Dart text, in order."""
    return GRAMMAR.tokens(source)
