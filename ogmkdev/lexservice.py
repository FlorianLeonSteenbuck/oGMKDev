"""The tokenizers of the program as one place: language name -> tokens, and a background service that runs them.

Every tokenizer returns tokens with ``kind``, ``start`` and ``end`` (character offsets). The parsers and the project index
use the lexer modules directly; the highlighting, the frame and other callers ask this module, so a language is registered
once. :class:`TokenService` runs a tokenization in a thread of its own, as the other background services do.

The modes of :data:`ogmkdev.syntax.MODE_LANGUAGES` are coloured from these tokenizers: the Python ports of Howl's lexers
(``howl/bundles/*/*_lexer.moon``). The other modes keep the Howl lexers that run inside the editor.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional, Sequence

from .lexers import (baredown_lexer, c_lexer, coffeescript_lexer, css_lexer, cucumber_lexer, cython_lexer,
                     dart_lexer, ecmascript_lexer, erb_lexer, etlua_lexer, go_lexer, haml_lexer,
                     howl_javascript_lexer, howl_php_lexer, howl_python_lexer, howl_typescript_lexer, html_lexer,
                     jade_lexer, jinja2_lexer, lisp_lexer, lua_lexer, mail_lexer, markdown_lexer, moonscript_lexer,
                     nim_lexer, pascal_lexer, php_lexer, python_lexer, ruby_lexer, rust_lexer, sql_lexer,
                     terraform_lexer, typescript_lexer, yaml_lexer, zig_lexer)
from .service import Cancelled, Service

# (source, dialect) -> tokens; dialect is used by SQL only
Tokenizer = Callable[[str, Optional[str]], Sequence[Any]]

REGISTRY: Dict[str, Tokenizer] = {
    "ecmascript": lambda source, dialect: ecmascript_lexer.tokenize(source),
    "jsx": lambda source, dialect: ecmascript_lexer.tokenize(source),
    "typescript": lambda source, dialect: typescript_lexer.tokenize(source),
    "tsx": lambda source, dialect: typescript_lexer.tokenize(source),
    "php": lambda source, dialect: php_lexer.tokenize(source),
    "python": lambda source, dialect: python_lexer.tokenize(source),
    "pypy": lambda source, dialect: python_lexer.tokenize(source),
    "sql": lambda source, dialect: sql_lexer.tokenize(source, dialect),
    "baredown": lambda source, dialect: baredown_lexer.tokenize(source),
    # the Howl lexers ported to Python: their token kinds are Howl's own style names
    "css": lambda source, dialect: css_lexer.tokenize(source),
    "cucumber": lambda source, dialect: cucumber_lexer.tokenize(source),
    "lisp": lambda source, dialect: lisp_lexer.tokenize(source),
    "yaml": lambda source, dialect: yaml_lexer.tokenize(source),
    "c": lambda source, dialect: c_lexer.tokenize(source),
    "go": lambda source, dialect: go_lexer.tokenize(source),
    "rust": lambda source, dialect: rust_lexer.tokenize(source),
    "zig": lambda source, dialect: zig_lexer.tokenize(source),
    "terraform": lambda source, dialect: terraform_lexer.tokenize(source),
    "lua": lambda source, dialect: lua_lexer.tokenize(source),
    "moonscript": lambda source, dialect: moonscript_lexer.tokenize(source),
    "dart": lambda source, dialect: dart_lexer.tokenize(source),
    "nim": lambda source, dialect: nim_lexer.tokenize(source),
    "pascal": lambda source, dialect: pascal_lexer.tokenize(source),
    "ruby": lambda source, dialect: ruby_lexer.tokenize(source),
    "mail": lambda source, dialect: mail_lexer.tokenize(source),
    "etlua": lambda source, dialect: etlua_lexer.tokenize(source, dialect),
    "html": lambda source, dialect: html_lexer.tokenize(source),
    "jinja2": lambda source, dialect: jinja2_lexer.tokenize(source, dialect),
    "howl-javascript": lambda source, dialect: howl_javascript_lexer.tokenize(source),
    "howl-python": lambda source, dialect: howl_python_lexer.tokenize(source),
    "howl-typescript": lambda source, dialect: howl_typescript_lexer.tokenize(source),
    "howl-php": lambda source, dialect: howl_php_lexer.tokenize_for(source),
    "markdown": lambda source, dialect: markdown_lexer.tokenize(source),
    "coffeescript": lambda source, dialect: coffeescript_lexer.tokenize(source),
    "litcoffeescript": lambda source, dialect: coffeescript_lexer.tokenize_literate(source),
    "cython": lambda source, dialect: cython_lexer.tokenize(source),
    "erb": lambda source, dialect: erb_lexer.tokenize(source, dialect),
    "haml": lambda source, dialect: haml_lexer.tokenize(source),
    "jade": lambda source, dialect: jade_lexer.tokenize(source),
}


def languages() -> List[str]:
    """The languages with a tokenizer, sorted."""
    return sorted(REGISTRY)


def tokens(language: str, source: str, dialect: Optional[str] = None) -> Optional[List[Any]]:
    """The tokens of source in language, or None when no tokenizer is registered for it."""
    tokenizer = REGISTRY.get(language)
    if tokenizer is None:
        return None
    return list(tokenizer(source, dialect))


class TokenService(Service):
    """Tokenizes a text in a thread of its own. The result is a list of (kind, start, end) tuples, or None for a language
    without a tokenizer. A job that is cancelled delivers nothing."""

    label = "Tokens"

    def run(self, cancel: threading.Event, language: str, source: str, dialect: Optional[str] = None):
        if cancel.is_set():
            raise Cancelled()
        found = tokens(language, source, dialect)
        if cancel.is_set():
            raise Cancelled()
        if found is None:
            return None
        return [(token.kind, token.start, token.end) for token in found]
