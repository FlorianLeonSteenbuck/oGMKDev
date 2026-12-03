"""Lua templates (etlua), ported from Howl's lexer (howl/bundles/lua/etlua_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The template is composed with the lexer of its base language, html unless the file name names another one, as Howl's etlua
mode does: each expansion ``<% ... %>`` or ``<%= ... %>`` is lexed as Lua, by the Lua lexer (Howl's sub_lex).
"""

from typing import Any, Dict, List

from . import modes
from .dsl import ANY, Rule, any_of, capture, compose, lexer, match_back, match_until, sequence, sub_lex
from .lua_lexer import GRAMMAR as LUA_GRAMMAR
from .peg import Cg, P, S, Token

expansion_start = P("<%") * S("=-") ** -1
expansion_end = P("-") ** -1 * "%>"

rules: dict = {}

rules["all"] = any_of(Rule(rules, "expansion"), Rule(rules, "string"))
rules["expansion"] = sequence(
    capture("operator", expansion_start),
    sub_lex(LUA_GRAMMAR, expansion_end),
    capture("operator", expansion_end),
)
rules["string_chunk"] = sequence(
    capture("string", match_until(any_of(Rule(rules, "expansion"), match_back("etlua_str_del")), ANY)),
    sequence(Rule(rules, "expansion"), Rule(rules, "string_chunk")) ** -1,
)
rules["string"] = sequence(
    capture("string", Cg(S("'\""), "etlua_str_del")),
    Rule(rules, "string_chunk"),
    capture("string", match_back("etlua_str_del")) ** -1,
)

_GRAMMARS: Dict[str, Any] = {}


def grammar_for(base: str) -> Any:
    """The template on the lexer of the base language: the expansions first, then the base's rules. A base that is not
    ported gives the template's rules alone."""
    if base not in _GRAMMARS:
        base_lexer = modes.lexer_for_mode(base)
        _GRAMMARS[base] = lexer(compose(base_lexer, Rule(rules, "all")) if base_lexer else Rule(rules, "all"))
    return _GRAMMARS[base]


def tokenize(source: str, dialect: Any = None) -> List[Token]:
    """The tokens of a Lua template, in order. The dialect is the base language, html by default."""
    return grammar_for(dialect or "html").tokens(source)
