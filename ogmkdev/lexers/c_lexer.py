"""C and C++ keywords, ported from Howl's lexer (howl/bundles/c/c_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import (EOS, alpha, any_of, capture, complement, digit, eol, float_number, hexadecimal, hexadecimal_float, lexer,
                  match_back, octal, scan_to, scan_until, sequence, space, span, upper, word)
from .peg import Cg, P, R, S, Token

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0
ws = capture("whitespace", S(" \t\r\n"))
continuation_ws = capture("continue", S(" \t\r\n"))
combining_ws = capture("combiner", S(" \t\r\n") ** 1)

identifier = capture("identifier", ident)

keyword = capture("keyword", word(
    # C++ keywords
    "alignas", "alignof", "and_eq", "and", "asm", "bitand", "bitor",
    "catch", "class", "compl", "constexpr",
    "const_cast", "decltype", "delete", "dynamic_cast", "explicit", "export",
    "friend", "final", "mutable", "namespace", "new", "noexcept", "not_eq",
    "not", "nullptr", "operator", "or_eq", "or", "private", "protected",
    "public", "reinterpret_cast", "static_assert", "static_cast", "template",
    "this", "thread_local", "throw", "try", "typeid", "typename",
    "union", "using", "virtual", "while", "xor_eq", "xor",
    # C keywords
    "auto", "break", "case", "_Complex", "const", "continue", "default", "do",
    "else", "enum", "extern", "for", "goto", "if", "_Imaginary", "inline",
    "register", "restrict", "return", "signed", "sizeof", "static", "struct",
    "switch", "typedef", "union", "volatile", "while",
))
type_word = capture("type", word(
    "bool", "char16_t", "char32_t", "char", "_Bool", "double", "float", "int",
    "long", "short", "unsigned", "void", "wchar_t",
))

attribute_spec = sequence(
    capture("operator", "[["),
    capture("special", scan_until("]]")),
    capture("operator", "]]"),
    ws ** 0,
)

classdef = any_of(
    sequence(
        capture("keyword", word("enum", "union")),
        combining_ws,
        capture("type_def", ident),
        continuation_ws ** 0,
        any_of(EOS, capture("operator", "{")),
    ),
    sequence(
        capture("keyword", word("class", "struct")),
        combining_ws,
        attribute_spec ** 0,
        capture("type_def", ident) * (capture("operator", P("::")) + capture("type_def", ident)) ** 0,
        continuation_ws ** 0,
        any_of(EOS, capture("operator", S(":{<")), capture("keyword", any_of("virtual", "final"))),
    ),
)
unfinished = sequence(
    capture("keyword", word("class", "struct", "enum", "union")),
    combining_ws,
    EOS,
)

operator = capture("operator", S("+-*/%=<>~&^|!(){}[];.,?:"))
comment = capture("comment", any_of(P("//") * scan_until(eol), span("/*", "*/")))
char_constant = span("'", "'", "\\")
number = capture("number", any_of(
    char_constant, float_number, hexadecimal_float, hexadecimal, octal, R("19") * digit ** 0,
))
special = capture("special", word(
    "NULL", "TRUE", "FALSE", "__FILE__",
    "__LINE__", "__DATE__", "__TIME__", "__TIMESTAMP__",
    "true", "false",
))
string = capture("string", span('"', '"', "\\"))

# a raw string R"delim( ... )delim": the delimiter is kept in a group, and the text ends at the closing delimiter
raw_str_start = sequence(
    capture("special", "R"),
    capture("string", P('"') * Cg(scan_until("("), "delim") * P("(")),
)
raw_str_tail = capture("string", scan_to(P(")") * match_back("delim") * P('"')))
raw_string = raw_str_start * raw_str_tail

preproc = capture("preproc", P("#") * complement(space) ** 1)
include_stmt = sequence(
    capture("preproc", "#include"),
    ws ** 0,
    capture("operator", "<"),
    capture("string", complement(">") ** 1),
    capture("operator", ">"),
)

constant = capture("constant", word(any_of("_", upper) ** 1 * any_of("_", upper, digit) ** 0))

GRAMMAR = lexer(any_of(
    include_stmt, preproc, comment, raw_string, string, unfinished, classdef, type_word, keyword, special, operator,
    number, constant, identifier,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a C text, in order."""
    return GRAMMAR.tokens(source)
