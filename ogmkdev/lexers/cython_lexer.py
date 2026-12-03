"""Cython, ported from Howl's lexer (howl/bundles/cython/cython_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

Cython is Python with the declarations of cdef and cpdef and the C types. The rules of the Cython lexer come first, and the
Python lexer lexes the rest of the text, as Howl composes them (:data:`GRAMMAR`).
"""

from typing import List

from .dsl import alpha, any_of, capture, compose, digit, lexer, sequence, space, word
from .howl_python_lexer import GRAMMAR as PYTHON_GRAMMAR
from .peg import P, S, Token

name = (alpha + P("_")) ** 1 * (alpha + digit + P("_")) ** 0

keyword = capture("keyword", word(
    "cimport", "cdef", "cpdef", "ctypedef", "struct", "union", "include", "inline", "public", "extern",
))
typename = capture("type", word(
    "enum", "char", "short", "int", "long", "float", "double", "bint", "unsigned", "object",
))
operator = capture("operator", S("[]*<>"))
cython_fdecl = sequence(
    capture("keyword", word("cdef", "cpdef")),
    sequence(capture("whitespace", space ** 0), any_of(keyword, typename, operator)) ** 0,
    capture("whitespace", space ** 0),
    capture("fdecl", name),
    capture("whitespace", space ** 0),
    capture("operator", P("(")),
)
cython_rules = any_of(cython_fdecl, keyword, typename)

GRAMMAR = lexer(compose(PYTHON_GRAMMAR, cython_rules))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Cython text, in order."""
    return GRAMMAR.tokens(source)
