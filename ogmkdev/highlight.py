"""Syntax highlighting spans computed by our own tokenizers (no external grammar files).

Each language returns ``(style, start, end)`` spans. The GUI turns each style into a text tag
named ``hl-<style>``; the colors come from :mod:`ogmkdev.theme`. Offsets are character offsets in the text.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from . import lexservice

Span = Tuple[str, int, int]

_ECMASCRIPT_STYLE = {"keyword": "keyword", "string": "string", "comment": "comment", "number": "number",
                     "regexp": "regexp", "punctuator": "operator", "error": "error"}
_TYPESCRIPT_STYLE = dict(_ECMASCRIPT_STYLE, type="type")
_PYTHON_STYLE = {"keyword": "keyword", "string": "string", "comment": "comment",
                 "number": "number", "operator": "operator"}
_PHP_STYLE = {"keyword": "keyword", "string": "string", "heredoc": "string", "nowdoc": "string",
              "comment": "comment", "doc": "comment", "number": "number", "variable": "variable",
              "attr": "attribute", "cast": "keyword", "error": "error"}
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


def spans(language: str, source: str, dialect: Optional[str] = None) -> List[Span]:
    """The coloured spans of source. The tokens come from :mod:`ogmkdev.lexservice`; baredown colours every token by its kind."""
    found = lexservice.tokens(language, source, dialect)
    if found is None:
        return []
    if language == "baredown":
        return [(token.kind, token.start, token.end) for token in found]
    styles = _STYLES.get(language)
    if styles is None:
        return []
    return [(styles[token.kind], token.start, token.end) for token in found if token.kind in styles]
