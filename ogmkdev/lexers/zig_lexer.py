"""Zig, ported from Howl's lexer (howl/bundles/zig/zig_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import (ANY, alpha, any_of, capture, digit, eol, float_number, lexer, lower, scan_until, sequence, space, span,
                  upper, word)
from .peg import P, R, S, Token

ident = (alpha + "_") ** 1 * (alpha + digit + "_") ** 0

line_comment = P("//") * scan_until(eol)
comment = capture("comment", line_comment)

hex_digit = R("09") + R("af") + R("AF")

dq_str = span('"', '"', "\\")
# a UTF-8 sequence of Howl's lexer is one character of the text, which is what it matches here
utf8 = ANY
ascii_esc = P("\\") * S("trn'\"\\0")
unicode_esc = P("\\u{") * hex_digit ** 1 * P("}")
hex_esc = P("\\x") * hex_digit ** 1
char = P("'") * (unicode_esc + hex_esc + ascii_esc + utf8) * P("'")
string = capture("string", any_of(dq_str, char))

multi_span = P("\\\\") * scan_until(eol)
multi_string = capture("string", multi_span)

binary = P("0b") * S("01") ** 1
oct_number = P("0o") * S("01234567") ** 1
hex_number = P("0x") * hex_digit ** 1
decimal = digit ** 1
floats = float_number * (S("eE") * S("+-") ** -1 * decimal) ** -1
number = capture("number", any_of(binary, hex_number, oct_number, decimal, floats))

keyword = capture("keyword", word(
    "align", "allowzero", "and", "anyframe", "asm", "async", "await", "break",
    "callconv", "catch", "comptime", "const", "continue", "defer", "else",
    "enum", "errdefer", "error", "export", "extern", "fn", "for", "if",
    "inline", "noalias", "orelse", "or", "packed", "promise", "pub", "resume",
    "return", "linksection", "struct", "suspend", "switch", "test",
    "threadlocal", "try", "union", "unreachable", "usingnamespace", "var",
    "volatile", "while",
))
special = capture("special", word("true", "false", "null", "undefined"))

builtin = capture("function", word(
    "@addWithOverflow", "@alignCast", "@alignOf", "@as", "@asyncCall",
    "@atomicLoad", "@atomicRmw", "@atomicStore", "@bitCast", "@bitOffsetOf",
    "@bitReverse", "@bitSizeOf", "@boolToInt", "@breakpoint", "@byteOffsetOf",
    "@byteSwap", "@call", "@cDefine", "@ceil", "@cImport", "@cInclude", "@clz",
    "@cmpxchgStrong", "@cmpxchgWeak", "@compileError", "@compileLog", "@cos",
    "@ctz", "@cUndef", "@divExact", "@divFloor", "@divTrunc", "@embedFile",
    "@enumToInt", "@errorName", "@errorReturnTrace", "@errorToInt",
    "@errSetCast", "@exp2", "@export", "@exp", "@fabs", "@fence",
    "@fieldParentPtr", "@field", "@floatCast", "@floatToInt", "@floor",
    "@frameAddress", "@frameSize", "@frame", "@Frame", "@hasDecl",
    "@hasField", "@import", "@intCast", "@intToEnum", "@intToError",
    "@intToFloat", "@intToPtr", "@log10", "@log2", "@log", "@memcpy",
    "@memset", "@mod", "@mulAdd", "@mulWithOverflow", "@OpaqueType",
    "@panic", "@popCount", "@ptrCast", "@ptrToInt", "@rem", "@returnAddress",
    "@round", "@setAlignStack", "@setCold", "@setEvalBranchQuota",
    "@setFloatMode", "@setRuntimeSafety", "@shlExact", "@shlWithOverflow",
    "@shrExact", "@shuffle", "@sin", "@sizeOf", "@splat", "@sqrt",
    "@subWithOverflow", "@tagName", "@TagType", "@This", "@truncate",
    "@trunc", "@typeInfo", "@typeName", "@TypeOf", "@Type", "@unionInit",
    "@Vector",
))

struct_def = sequence(
    capture("keyword", word("struct", "enum", "error", "union")),
    capture("whitespace", space ** 1),
    capture("type_def", ident),
)
fdecl = sequence(
    capture("keyword", "fn"),
    capture("whitespace", space ** 1),
    capture("fdecl", ident),
)

primitive = word(
    "anyerror", "bool", "c_int", "c_longdouble", "c_longlong", "c_long",
    "comptime_float", "comptime_int", "c_short", "c_uint", "c_ulonglong",
    "c_ulong", "c_ushort", "c_void", "f128", "f16", "f32", "f64", "isize",
    "noreturn", "type", "usize", "void",
)
type_word = capture("type", any_of(primitive))
integer = P("i") * digit ** 1
integer_type = capture("type", integer)
unsigned = P("u") * digit ** 1
unsigned_type = capture("type", unsigned)

important = upper ** 1 * (upper + lower + digit + "_") ** 0
important_name = capture("constant", important)

identifier = capture("identifier", ident)
operator = capture("operator", S("+=%-*/<>&|^~?!:;,.()[]{}"))

GRAMMAR = lexer(any_of(
    comment, string, multi_string, number, keyword, special, builtin, struct_def, fdecl, type_word, integer_type,
    unsigned_type, important_name, identifier, operator,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Zig text, in order."""
    return GRAMMAR.tokens(source)
