"""Go, ported from Howl's lexer (howl/bundles/go/go_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import Any, Dict, List

from .dsl import (ANY, alpha, any_of, capture, digit, eol, float_number, hexadecimal, hexadecimal_float, lexer, octal, Rule,
                  scan_until, sequence, space, span, word)
from .peg import P, R, S, Token

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0
ws = capture("whitespace", space)

identifier = capture("identifier", ident)

keyword = capture("keyword", word(
    "break", "case", "chan", "const", "continue", "default", "defer", "else",
    "fallthrough", "for", "func", "go", "goto", "if", "import", "interface",
    "map", "package", "range", "return", "select", "struct", "switch", "type",
    "var",
))
type_word = capture("type", word(
    "bool", "byte", "complex64", "complex128", "float32", "float64", "int8",
    "int16", "int32", "int64", "rune", "string", "uint8", "uint16", "uint32", "uint64",
    "complex", "int", "uint", "uintptr",
))
builtin = capture("function", word(
    "append", "cap", "close", "complex", "copy", "delete", "imag", "len", "make",
    "new", "panic", "print", "println", "real", "recover",
))

# the rules by name; the lexer's pattern is the rule 'all'
rules: Dict[str, Any] = {}

# the parameters of a receiver are tokens of the lexer again, up to the closing parenthesis
fdecl = sequence(
    capture("keyword", "func"),
    any_of(
        sequence(
            ws ** 0,
            capture("operator", "("),
            ((Rule(rules, "all") + ANY + ws) - P(")")) ** 0,
            capture("operator", ")"),
            ws ** 0,
        ),
        ws ** 1,
    ),
    capture("fdecl", ident),
)
type_def = sequence(capture("keyword", "type"), ws ** 1, capture("type_def", ident))
operator = capture("operator", S("+-*/%&|^<>=!:;.,()[]{}"))
comment = capture("comment", any_of(P("//") * scan_until(eol), span("/*", "*/")))
char_constant = span("'", "'", "\\")
number = capture("number", any_of(
    char_constant, float_number, hexadecimal_float, hexadecimal, octal, R("19") * digit ** 0,
))
string = capture("string", any_of(span('"', '"', "\\"), span("`", "`")))
constant = capture("special", word("true", "false", "iota", "nil"))

rules["all"] = any_of(
    comment, string, fdecl, type_def, type_word, keyword, builtin, operator, number, constant, identifier,
)
GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a Go text, in order."""
    return GRAMMAR.tokens(source)
