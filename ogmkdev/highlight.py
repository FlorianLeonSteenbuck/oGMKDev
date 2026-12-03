"""Syntax highlighting spans computed by our own tokenizers (no external grammar files).

Each language returns ``(style, start, end)`` spans. The GUI turns each style into a text tag
named ``hl-<style>``; the colors come from :mod:`ogmkdev.theme`. Offsets are character offsets in the text.
"""

from __future__ import annotations

from typing import Any, List, NamedTuple, Optional, Tuple

from . import lexservice

Span = Tuple[str, int, int]


class _Piece(NamedTuple):
    """A token made by the highlighting from a tokenizer's token: a kind and its offsets."""
    kind: str
    start: int
    end: int


_ECMASCRIPT_STYLE = {"keyword": "keyword", "string": "string", "comment": "comment", "number": "number",
                     "regexp": "regexp", "punctuator": "operator", "error": "error"}
_TYPESCRIPT_STYLE = dict(_ECMASCRIPT_STYLE, type="type")
_PYTHON_STYLE = {"keyword": "keyword", "string": "string", "comment": "comment",
                 "number": "number", "operator": "operator"}
# the open tag (<?php) is a comment, as in Howl's PHP lexer; the closing tag and the markup are not coloured
_PHP_STYLE = {"keyword": "keyword", "string": "string", "heredoc": "string", "nowdoc": "string",
              "comment": "comment", "doc": "comment", "number": "number", "variable": "variable",
              "attr": "attribute", "cast": "keyword", "error": "error", "operator": "operator", "open": "comment"}
_SQL_STYLE = {"keyword": "keyword", "string": "string", "comment": "comment", "number": "number",
              "engine": "engine", "operator": "operator"}

# the style of each token kind per language; a token kind not listed is not coloured
_STYLES = {
    "ecmascript": _ECMASCRIPT_STYLE,
    "typescript": _TYPESCRIPT_STYLE,
    "tsx": _TYPESCRIPT_STYLE,
    # JSX text is not code for the lexer: its error tokens are not coloured
    "jsx": {kind: style for kind, style in _ECMASCRIPT_STYLE.items() if kind != "error"},
    "php": _PHP_STYLE,
    "sql": _SQL_STYLE,
    "python": _PYTHON_STYLE,
    "pypy": _PYTHON_STYLE,
}

# the languages whose template literals have substitutions: the code of ${...} is coloured as code
_TEMPLATE_LANGUAGES = ("ecmascript", "jsx", "typescript", "tsx")
# TypeScript: the name that follows one of these keywords is a type
_TYPE_DECLARATIONS = ("type", "interface", "enum", "class")

# the languages whose tokenizers name their tokens with Howl's own styles (ogmkdev/lexers/*_lexer.py, ported from Howl's
# lexers): their kinds are the styles, with no mapping
_NATIVE_LANGUAGES = frozenset({
    "baredown", "c", "coffeescript", "css", "cucumber", "cython", "dart", "erb", "etlua", "go", "haml",
    "howl-javascript", "howl-python", "howl-typescript", "howl-php",
    "html", "jade", "jinja2", "lisp", "litcoffeescript", "lua", "mail", "markdown",
    "moonscript", "nim", "pascal", "ruby", "rust", "terraform", "yaml", "zig",
})


def spans(language: str, source: str, dialect: Optional[str] = None) -> List[Span]:
    """The coloured spans of source. The tokens come from :mod:`ogmkdev.lexservice`."""
    found = lexservice.tokens(language, source, dialect)
    if found is None:
        return []
    if language in _NATIVE_LANGUAGES:
        return [(token.kind, token.start, token.end) for token in found]
    styles = _STYLES.get(language)
    if styles is None:
        return []
    pieces: List[Any] = list(found)
    if language in _TEMPLATE_LANGUAGES:
        pieces = _with_substitutions(language, source, pieces)
    if language in ("typescript", "tsx"):
        pieces = _with_declared_types(source, pieces)
    return [(styles[piece.kind], piece.start, piece.end) for piece in pieces if piece.kind in styles]


def _with_substitutions(language: str, source: str, found: List[Any]) -> List[Any]:
    """The template literals cut at their substitutions: the text of the template is a string, the code of each
    ${...} is tokenized as code, and the braces are operators."""
    pieces: List[Any] = []
    for token in found:
        if token.kind == "string" and source.startswith("`", token.start) and "${" in source[token.start:token.end]:
            pieces.extend(_split_template(language, source, token.start, token.end))
        else:
            pieces.append(token)
    return pieces


def _split_template(language: str, source: str, start: int, end: int) -> List[_Piece]:
    pieces: List[_Piece] = []
    position = start
    opening = source.find("${", start, end)
    while opening != -1:
        if opening > position:
            pieces.append(_Piece("string", position, opening))
        pieces.append(_Piece("punctuator", opening, opening + 2))
        # the code runs to the brace that closes the substitution; nested braces are counted
        code_start = opening + 2
        depth, cursor = 1, code_start
        while cursor < end and depth:
            if source[cursor] == "{":
                depth += 1
            elif source[cursor] == "}":
                depth -= 1
            cursor += 1
        code_end = cursor - 1 if depth == 0 else end
        for token in lexservice.tokens(language, source[code_start:code_end]) or []:
            pieces.append(_Piece(token.kind, code_start + token.start, code_start + token.end))
        if depth == 0:
            pieces.append(_Piece("punctuator", code_end, code_end + 1))
        position = cursor
        opening = source.find("${", position, end)
    if position < end:
        pieces.append(_Piece("string", position, end))
    return pieces


def _with_declared_types(source: str, found: List[Any]) -> List[Any]:
    """The name that follows type, interface, enum or class is a type."""
    pieces: List[Any] = []
    previous: Any = None
    for token in found:
        if (token.kind == "identifier" and previous is not None and previous.kind == "keyword"
                and source[previous.start:previous.end] in _TYPE_DECLARATIONS):
            pieces.append(_Piece("type", token.start, token.end))
        else:
            pieces.append(token)
        previous = token
    return pieces
