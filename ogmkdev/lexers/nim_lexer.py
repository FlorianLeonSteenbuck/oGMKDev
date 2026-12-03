"""Nim, ported from Howl's lexer (howl/bundles/nim/nim_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
Nim's words match in any case, underscores aside, except for the first letter (nim_identifier). The rules that refer to
each other (the format strings) are kept in a dictionary, as the grammar of Howl's lexer.
"""

from typing import Any, Dict, List

from .dsl import (ANY, EOS, B, alpha, any_of, capture, complement, digit, eol, lexer, Rule, scan_until, sequence, space,
                  span, upper, word_char, xdigit)
from .peg import Pattern, P, R, S, Token


def nim_identifier(identifier: str) -> Pattern:
    """The word as Nim reads it: its first letter as written, the others in either case, underscores optional, and no
    word character after it."""
    pattern = (-B(1) + B(-word_char)) * P(identifier[0])
    for char in identifier[1:]:
        pattern = pattern * (P("_") ** -1) * (P(char.lower()) + P(char.upper()))
    return pattern * ~(-word_char)


KEYWORDS = [
    "addr", "and", "as", "asm", "atomic", "bind", "block", "break", "case",
    "cast", "concept", "const", "continue", "converter", "defer", "discard",
    "distinct", "div", "do", "elif", "else", "end", "enum", "except", "export",
    "finally", "for", "from", "func", "if", "import", "in",
    "include", "interface", "is", "isnot", "iterator", "let", "macro",
    "method", "mixin", "mod", "nil", "not", "notin", "object", "of", "or",
    "out", "proc", "ptr", "raise", "ref", "return", "shl", "shr", "static",
    "template", "try", "tuple", "type", "using", "var", "when", "while",
    "with", "without", "xor", "yield",
]

BUILTIN_TYPES = [
    "int", "int8", "int16", "int32", "int64", "uint", "uint8", "uint16", "uint32", "uint64",
    "float", "float32", "float64", "bool", "char", "string", "cstring", "pointer", "expr", "stmt",
    "typedesc", "void", "auto", "any", "untyped", "typed", "range", "array", "openArray", "varargs",
    "seq", "set", "byte", "clong", "culong", "cchar", "cschar", "cshort", "cint", "csize",
    "clonglong", "cfloat", "cdouble", "clongdouble", "cuchar", "cushort", "cuint", "culonglong", "cstringArray",
]

keyword = capture("keyword", -B(".") * any_of([nim_identifier(word) for word in KEYWORDS]))
builtin = capture("type", -B(".") * any_of([nim_identifier(word) for word in BUILTIN_TYPES]))

comment = capture("comment", P("#") * scan_until(eol))
operator = capture("operator", S("=+-*/<>@$~&%|!?^.:\\[]{}(),"))
ident = (alpha + "_") ** 1 * (alpha + digit + S("_")) ** 0
backquoted_name = span("`", "`")
identifier = capture("identifier", ident)

function_name = capture("whitespace", space ** 1) * capture("fdecl", any_of(ident, backquoted_name))
function_export_marker = capture("whitespace", space ** 0) * capture("special", P("*") ** -1)
proc_fdecl = capture("keyword", nim_identifier("proc")) * function_name * function_export_marker
iterator_fdecl = capture("keyword", nim_identifier("iterator")) * function_name * function_export_marker
method_fdecl = capture("keyword", nim_identifier("method")) * function_name * function_export_marker
template_fdecl = capture("keyword", nim_identifier("template")) * function_name * function_export_marker
macro_fdecl = capture("keyword", nim_identifier("macro")) * function_name * function_export_marker

boolean = capture("special", nim_identifier("true") + nim_identifier("false"))

type_name = capture("type", upper ** 1 * (alpha + digit + "_") ** 0)
backquoted_type_name = capture("type", P("`") * type_name * P("`"))

pragma = capture("preproc", span("{.", "}"))

hex_digit_run = xdigit ** 1 * (P("_") * xdigit ** 1) ** 0
hexadecimal_number = P("0") * S("xX") * hex_digit_run
oct_digit_run = R("07") ** 1 * (P("_") * R("07") ** 1) ** 0
octal_number = P("0") * S("oO") ** -1 * oct_digit_run
binary_digit_run = S("01") ** 1 * (P("_") * S("01") ** 1) ** 0
binary_number = P("0") * S("bB") * binary_digit_run
digit_run = digit ** 1 * (P("_") * digit ** 1) ** 0
simple_number = digit_run
number_with_point = digit_run * "." * digit_run

integer_size_suffix = capture("special", P("'") * (P("i") + P("u")) * any_of("8", "16", "32", "64"))
float_size_suffix = capture("special", P("'") * P("f") * any_of("32", "64"))
exponent_suffix = capture("special", S("eE")) * capture("number", S("-+") ** -1 * digit_run)

integer = capture("number", any_of(octal_number, hexadecimal_number, binary_number, simple_number))
number_simple = capture("number", simple_number) * exponent_suffix * (float_size_suffix ** -1)
number_point = capture("number", number_with_point) * (exponent_suffix ** -1) * (float_size_suffix ** -1)
number_integer = integer * (integer_size_suffix ** -1)
# no letter, digit or underscore may follow a number
number = (number_simple + number_point + number_integer) * ~(-(alpha + digit + S("_")))

plain_string = capture("string", span('"', '"', "\\"))
tq_string = capture("string", span('"""', P('"""') * -P('"')))

raw_string = sequence(
    capture("special", S("rR")),
    # two double quotes inside are an escaped quote; any other character but a quote is text
    capture("string", P('"') * (P('""') + complement('"')) ** 0 * P('"')),
)

char = capture("char", B(-digit) * span("'", "'", "\\"))

rules: Dict[str, Any] = {}


def fmt_string_chunk(name: str, close: Any, escape: Any = None) -> Pattern:
    """A chunk of a format string: its text up to the close, the escape or an opening brace; a brace opens an
    interpolation, and the chunk goes on after it (Howl's nim_fmt_string_chunk)."""
    close_p = P(close)
    stop = close_p + P("{")
    escape_p = None
    if escape is not None:
        escape_p = P(escape)
        stop = escape_p + stop
    choices = any_of(
        capture("string", close_p),
        EOS,
        sequence(
            any_of(capture("string", "{{"), Rule(rules, "fmt_string_interpolation"), capture("string", ANY)),
            Rule(rules, name + "_fmt_string_chunk"),
        ),
    )
    if escape_p is not None:
        escaped = sequence(capture("string", escape_p), Rule(rules, name + "_fmt_string_chunk"))
        choices = escaped + choices
    return sequence(capture("string", scan_until(stop)), choices)


rules["all"] = any_of(
    number, Rule(rules, "string"), char, pragma, comment, iterator_fdecl, proc_fdecl, method_fdecl,
    template_fdecl, macro_fdecl, keyword, builtin, boolean, type_name, backquoted_type_name, identifier, operator,
)
rules["string"] = any_of(
    Rule(rules, "tq_fmt_string"), Rule(rules, "raw_fmt_string"), Rule(rules, "and_fmt_string"),
    raw_string, tq_string, plain_string,
)
rules["fmt_string_interpolation"] = sequence(
    capture("operator", "{"),
    ((Rule(rules, "all") + space + ANY) - S("}:")) ** 0,
    capture("special", (P(":") * complement("}") ** 0) ** -1),
    capture("operator", "}"),
)
rules["raw_fmt_string"] = sequence(
    capture("special", P("fmt")),
    capture("string", P('"')),
    Rule(rules, "raw_fmt_string_chunk"),
)
rules["raw_fmt_string_chunk"] = fmt_string_chunk("raw", '"', '""')
rules["tq_fmt_string"] = sequence(
    capture("special", any_of("fmt", "&")),
    capture("string", P('"""')),
    Rule(rules, "tq_fmt_string_chunk"),
)
rules["tq_fmt_string_chunk"] = fmt_string_chunk("tq", P('"""') * -P('"'))
rules["and_fmt_string"] = sequence(
    capture("special", "&"),
    capture("string", P('"')),
    Rule(rules, "and_fmt_string_chunk"),
)
rules["and_fmt_string_chunk"] = fmt_string_chunk("and", P('"'), P("\\") * ANY)

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a Nim text, in order."""
    return GRAMMAR.tokens(source)
