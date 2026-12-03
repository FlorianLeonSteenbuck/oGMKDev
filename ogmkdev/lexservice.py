"""The tokenizers of the program as one place: language name -> tokens, and a background service that runs them.

Every tokenizer returns tokens with ``kind``, ``start`` and ``end`` (character offsets). The parsers and the project index
use the lexer modules directly; the highlighting, the frame and other callers ask this module, so a language is registered
once. :class:`TokenService` runs a tokenization in a thread of its own, as the other background services do.

The Howl editor colours its text with its own LPeg lexers (``howl/bundles/*/*_lexer.moon``). Those run inside the editor
on every keystroke and are not moved here: their result is the editor's own, and only the Python side is served from here.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional, Sequence

from . import baredown
from .lexers import ecmascript_lexer, php_lexer, python_lexer, sql_lexer, typescript_lexer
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
    "baredown": lambda source, dialect: baredown.tokenize(source),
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
