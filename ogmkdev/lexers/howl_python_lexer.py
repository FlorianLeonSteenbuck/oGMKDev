"""Python, as Howl colours it, ported from Howl's lexer (howl/bundles/python/python_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The keywords, builtins, constants, decorators and f-string interpolations are Howl's own rules on the helpers of
:mod:`ogmkdev.lexers.dsl`. The Python mode is coloured by :mod:`ogmkdev.lexers.python_lexer`; this module is Howl's own
Python, which the Cython lexer is composed with.
"""

from typing import List

from .dsl import (ANY, EOS, Rule, alpha, any_of, capture, digit, eol, lexer, match_back, scan_until,
                  scan_until_capture, sequence, space, span, upper, word, xdigit)
from .peg import B, Cg, P, R, S, Token

KEYWORDS = (
    "and", "assert", "async", "as", "await", "break", "case", "class", "continue", "def", "del", "elif", "else",
    "except", "exec", "finally", "for", "from", "global", "if", "import", "in", "is", "lambda", "match", "nonlocal",
    "not", "or", "pass", "print", "raise", "return", "try", "while", "with", "yield",
)

FUNCTIONS = (
    "abs", "all", "any", "apply", "basestring", "bin", "bool", "buffer", "bytearray", "bytes", "callable", "chr",
    "classmethod", "cmp", "coerce", "compile", "complex", "copyright", "credits", "delattr", "dict", "dir", "divmod",
    "enumerate", "eval", "execfile", "exit", "file", "filter", "float", "format", "frozenset", "getattr", "globals",
    "hasattr", "hash", "help", "hex", "id", "input", "intern", "int", "isinstance", "issubclass", "iter", "len",
    "license", "list", "locals", "long", "map", "max", "memoryview", "min", "next", "object", "oct", "open", "ord",
    "pow", "property", "quit", "range", "raw_input", "reduce", "reload", "repr", "reversed", "round", "setattr", "set",
    "slice", "sorted", "staticmethod", "str", "sum", "super", "tuple", "type", "unichr", "unicode", "vars", "xrange",
    "zip",
)

CONSTANTS = (
    "ArithmeticError", "AssertionError", "AttributeError", "BaseException", "BufferError", "BytesWarning",
    "DeprecationWarning", "EOFError", "Ellipsis", "EnvironmentError", "Exception", "False", "FloatingPointError",
    "FutureWarning", "GeneratorExit", "IOError", "ImportError", "ImportWarning", "IndentationError", "IndexError",
    "KeyError", "KeyboardInterrupt", "LookupError", "MemoryError", "NameError", "None", "NotImplementedError",
    "NotImplemented", "OSError", "OverflowError", "PendingDeprecationWarning", "ReferenceError", "RuntimeError",
    "RuntimeWarning", "StandardError", "StopIteration", "SyntaxError", "SyntaxWarning", "SystemError",
    # Howl's list breaks this string over a line, so "SystemExit" is not one of its words
    "\n    SystemExit",
    "TabError", "True", "TypeError", "UnboundLocalError", "UnicodeDecodeError", "UnicodeEncodeError",
    "UnicodeError", "UnicodeTranslateError", "UnicodeWarning", "UserWarning", "ValueError", "Warning",
    "ZeroDivisionError",
)

name = (alpha + P("_")) ** 1 * (alpha + digit + P("_")) ** 0

keyword = capture("keyword", -B(".") * word(*KEYWORDS))
functions = capture("function", -B(".") * word(*FUNCTIONS))
constant = capture("constant", word(*CONSTANTS))
comment = capture("comment", P("#") * scan_until(eol))
operator = capture("operator", S("+-*/%~&^=!<>;:,.(){}[]|`"))
user_defined_constant = (capture("constant", (upper + (P("_") * upper)) * (upper + P("_")) ** 0)
                         * -~(alpha + digit))
dunder_identifier = capture("special", P("__") * (alpha ** 1 * (alpha + digit) ** 0) * P("__"))
identifier = capture("identifier", name)
fdecl = capture("keyword", "def") * capture("whitespace", space ** 1) * capture("fdecl", name)
classdef = capture("keyword", "class") * capture("whitespace", space ** 1) * capture("type_def", name)
self_word = capture("member", word("self"))
member = self_word * space ** 0 * capture("operator", P(".")) * space ** 0 * capture("member", name)
decorator = capture("preproc", P("@") * name * (P(".") * name) ** 0)

hexadecimal = P("0") * S("xX") * xdigit ** 1
octal = P("0") * S("oO") ** -1 * R("07") ** 1
binary = P("0") * S("bB") * R("01") ** 1
digit_run = digit ** 1
float_part = digit_run * P(".") * digit_run
basic_number = capture("number", any_of(hexadecimal, octal, binary, float_part, digit_run))
long_integer = capture("number", digit_run) * capture("special", S("lL"))
exponent_float = (capture("number", any_of(float_part, digit_run)) * capture("special", S("eE"))
                  * capture("number", S("+-") ** -1 * digit_run))
complex_number = capture("number", any_of(exponent_float, float_part, digit_run)) * capture("special", S("jJ"))
number = any_of(complex_number, exponent_float, long_integer, basic_number)

basic_string = capture("string", any_of(
    span('"""', '"""', "\\"), span("'''", "'''", "\\"), span('"', '"', "\\"), span("'", "'", "\\"),
))
raw_string = capture("special", S("rR")) * basic_string
encoded_string = capture("special", S("bBuU")) * any_of(raw_string, basic_string)
f_prefix = capture("special", any_of(S("rR") * S("fF"), S("fF") * S("rR"), S("fF")))
format_conv = capture("operator", P("!")) * capture("special", S("sra"))

rules: dict = {}
format_part = any_of(
    capture("number", digit_run),
    capture("operator", P("{")) * ((Rule(rules, "all") + space + ANY) - P("}")) ** 0 * capture("operator", P("}")),
    capture("special", ANY - S("{}")),
)
format_spec = capture("operator", P(":")) * format_part ** 0

rules["all"] = any_of(
    any_of(basic_string, raw_string, encoded_string, Rule(rules, "f_string")),
    comment, number, operator, fdecl, classdef, keyword, functions, constant, dunder_identifier,
    user_defined_constant, member, self_word, identifier, decorator,
)
rules["f_string"] = sequence(
    f_prefix,
    capture("string", Cg(any_of("'''", '"""', "'", '"'), "f_quote")),
    Rule(rules, "f_string_chunk"),
)
rules["f_string_interpolation"] = sequence(
    capture("operator", P("{")),
    ((Rule(rules, "all") + space + ANY) - (S("}:") + format_conv)) ** 0,
    format_conv ** -1,
    format_spec ** -1,
    capture("operator", P("}")),
)
rules["f_string_chunk"] = sequence(
    capture("string", scan_until_capture("f_quote", "\\", "{")),
    any_of(
        capture("string", match_back("f_quote")),
        EOS,
        sequence(
            any_of(
                capture("string", P("{{")),
                Rule(rules, "f_string_interpolation"),
                capture("string", ANY),
            ),
            Rule(rules, "f_string_chunk"),
        ),
    ),
)

GRAMMAR = lexer(Rule(rules, "all"))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Python text, in order."""
    return GRAMMAR.tokens(source)
