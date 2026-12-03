"""Rust, ported from Howl's lexer (howl/bundles/rust/rust_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The operators of Lua's precedence are kept as they are written in the Howl lexer, so the strings with an escape stop
where Howl's do.
"""

from typing import List

from .dsl import (ANY, alpha, any_of, capture, digit, eol, lexer, match_back, scan_to, scan_until, sequence, space, span,
                  upper, word)
from .peg import Cg, P, R, S, Token

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0

# comments
line_comment = P("//") * scan_until(eol)
block_comment = span("/*", "*/")
comment = capture("comment", any_of(line_comment, block_comment))

hex_digit = R("09") + R("af") + R("AF") + "_"
binary_digit = S("01") + "_"
octal_digit = R("07") + "_"
decimal_digit = digit + "_"
# Howl matches one byte where a char literal has one character: a character outside ASCII is no char literal
one_byte = R("\x00\x7f")

# strings and chars
escape_seq = P("\\") * (S("ntr\"\\'0") + P("x") * hex_digit * hex_digit + P("u{") * hex_digit ** 1 * P("}"))
dq_str_content = (escape_seq + ANY - P('"') - P("\\")) ** 0
dq_str = P('"') * dq_str_content * P('"')
raw_str_start = P("r") ** 0 * Cg(P("#") ** 0, "lvl") * P('"')
raw_str_end = P('"') * match_back("lvl")
raw_str = raw_str_start * scan_to(raw_str_end)

char_content = escape_seq + (one_byte - P("'") - P("\\"))
char = P("'") * char_content * P("'")

byte_dq_str_content = (escape_seq + ANY - P('"') - P("\\")) ** 0
byte_dq_str = P('b"') * byte_dq_str_content * P('"')
byte_raw_str_start = P("br") ** 0 * Cg(P("#") ** 0, "lvl") * P('"')
byte_raw_str_end = P('"') * match_back("lvl")
byte_raw_str = byte_raw_str_start * scan_to(byte_raw_str_end)

byte_char_content = escape_seq + (one_byte - P("'") - P("\\"))
byte_char = P("b'") * byte_char_content * P("'")

string = capture("string", any_of(byte_raw_str, raw_str, byte_dq_str, dq_str, byte_char, char))

# numbers: the decimal integer is last, so that it does not take the prefix of a float
integer_suffix = (S("iu") * S("8") + S("16") + S("32") + S("64") + S("128") + P("size")) ** -1
float_suffix = (P("f32") + P("f64")) ** -1
binary_number = P("0b") * binary_digit ** 1 * integer_suffix
octal_number = P("0o") * octal_digit ** 1 * integer_suffix
hex_number = P("0x") * hex_digit ** 1 * integer_suffix
decimal_number = decimal_digit ** 1 * integer_suffix
float_exp = S("eE") * S("+-") ** -1 * decimal_digit ** 1
float_lit = (decimal_digit ** 1 * P(".") * decimal_digit ** 0 + P(".") * decimal_digit ** 1
             + decimal_digit ** 1) * float_exp ** -1
floats = float_lit * float_suffix
number = capture("number", any_of(hex_number, binary_number, octal_number, floats, decimal_number))

keyword = capture("keyword", word(
    "as", "async", "await", "box", "break", "const", "continue", "crate",
    "dyn", "else", "enum", "extern", "fn", "for", "if", "impl",
    "in", "let", "loop", "match", "mod", "move", "mut", "pub", "ref",
    "return", "static", "struct", "super", "trait", "type", "union", "unsafe",
    "use", "where", "while",
))
special = capture("special", word("true", "false", "self"))

def_item = sequence(
    capture("keyword", word("mod", "struct", "enum", "trait", "type", "union")),
    capture("whitespace", space ** 1),
    capture("type_def", ident),
)
fdecl = sequence(
    capture("keyword", "fn"),
    capture("whitespace", space ** 1),
    capture("fdecl", ident),
)

primitive = word(
    "bool", "isize", "usize", "char", "str",
    "u8", "u16", "u32", "u64", "u128",
    "i8", "i16", "i32", "i64", "i128",
    "f32", "f64",
)
library = upper ** 1 * (alpha + digit + "_") ** 0
lifetime = P("'") * (ident + P("static"))
type_word = capture("type", any_of(lifetime, primitive))
type_library = capture("constant", library)

identifier = capture("identifier", ident)

# the longer operators come first, as in Howl's lexer
operator = capture("operator", any_of(
    "::", "->", "=>", "..", "..=",
    "==", "!=", ">=", "<=",
    "&&", "||",
    "<<", ">>",
    "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=",
    S("+-/*%<>!=^&|?:;,.()[]{}@#~$"),
))

attribute = capture("preproc", span(P("#![") + P("#["), P("]")))
extension = capture("special", any_of(ident * S("!")))

GRAMMAR = lexer(any_of(
    comment, attribute, def_item, fdecl, special, keyword, extension, string, type_library, type_word,
    number, operator, identifier,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Rust text, in order."""
    return GRAMMAR.tokens(source)
