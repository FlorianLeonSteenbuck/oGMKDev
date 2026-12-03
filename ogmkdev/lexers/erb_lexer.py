"""ERB templates, ported from Howl's lexer (howl/bundles/erb/erb_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The tags ``<% ... %>`` and ``<%= ... %>`` are Ruby, which the Ruby lexer colours; the text around them, and the quoted
strings that a tag interrupts, are lexed by the lexer of the template's base language. The base is html unless the file
name names another, as Howl's erb mode reads it.
"""

from typing import Any, Dict, List

from . import modes
from .dsl import ANY, Rule, any_of, capture, compose, lexer, match_back, match_until, sequence, sub_lex
from .peg import Cg, P, S, Token
from .ruby_lexer import GRAMMAR as RUBY_GRAMMAR

_rules: dict = {}
_rules["all"] = any_of(Rule(_rules, "expansion"), Rule(_rules, "string"))
_rules["expansion"] = sequence(
    capture("operator", P("<%") * P("=") ** -1),
    sub_lex(RUBY_GRAMMAR, "%>"),
    capture("operator", P("%>")),
)
_rules["string_chunk"] = sequence(
    capture("string", match_until(any_of(Rule(_rules, "expansion"), match_back("erb_str_del")), ANY)),
    sequence(Rule(_rules, "expansion"), Rule(_rules, "string_chunk")) ** -1,
)
_rules["string"] = sequence(
    capture("string", Cg(S("'\""), "erb_str_del")),
    Rule(_rules, "string_chunk"),
    capture("string", match_back("erb_str_del")) ** -1,
)

_GRAMMARS: Dict[str, Any] = {}


def grammar_for(base: str) -> Any:
    """The template on the lexer of its base language: the tags first, then the base's rules. A base without a lexer gives
    the tags alone."""
    if base not in _GRAMMARS:
        base_lexer = modes.lexer_for_mode(base)
        _GRAMMARS[base] = lexer(compose(base_lexer, Rule(_rules, "all")) if base_lexer else Rule(_rules, "all"))
    return _GRAMMARS[base]


def tokenize(source: str, dialect: Any = None) -> List[Token]:
    """The tokens of an ERB template, in order. The dialect is the base language's mode, html by default."""
    return grammar_for(dialect or "html").tokens(source)
