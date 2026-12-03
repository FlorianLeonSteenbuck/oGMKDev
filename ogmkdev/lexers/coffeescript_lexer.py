"""CoffeeScript and literate CoffeeScript, ported from Howl's lexers (howl/bundles/coffeescript/coffeescript_lexer.moon and
litcoffeescript_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The code is lexed by Howl's rules on the helpers of :mod:`ogmkdev.lexers.dsl`: :data:`GRAMMAR` is CoffeeScript, and the
JavaScript between backquotes is lexed by the JavaScript lexer. Literate CoffeeScript is Markdown whose indented blocks are
CoffeeScript (:data:`LITERATE_GRAMMAR`).
"""

from typing import List

from .dsl import (ANY, EOS, LazyLexer, Rule, alpha, any_of, blank, capture, compose, digit, eol, float_number, hexadecimal,
                  last_token_matches, lexer, line_start, lower, match_back, scan_through_indented, scan_until,
                  scan_until_capture, sequence, span, sub_lex, sub_lex_match_time, upper, word)
from .howl_javascript_lexer import GRAMMAR as JAVASCRIPT_GRAMMAR
from .markdown_lexer import GRAMMAR as MARKDOWN_GRAMMAR
from .peg import B, Cg, P, S, Token

KEYWORDS = (
    "new", "delete", "typeof", "instanceof", "in", "return", "throw", "break", "continue", "debugger",
    "if", "else", "switch", "for", "while", "do", "try", "catch", "finally", "class", "extends", "super", "yield",
    "undefined", "then", "unless", "until", "loop", "off", "by", "when",
    "and", "or", "isnt", "is", "not", "yes", "no", "on", "of", "from",
)
RESERVED = (
    "case", "default", "function", "var", "void", "with", "const", "let", "enum",
    "export", "import", "native", "__hasProp", "__extends", "__slice", "__bind",
    "__indexOf", "implements", "interface", "package", "private", "protected",
    "public", "static", "yield",
)

# the token before a slash ends with a character that is not a digit: Howl's last_token_matches r'[[,=(\\D]$'
_ENDS_IN_NON_DIGIT = (ANY ** 1) * B(ANY - digit)

ident = (alpha + P("_")) ** 1 * (alpha + digit + P("_")) ** 0
ws = capture("whitespace", blank ** 0)
identifier = capture("identifier", ident)
member = capture("member", (P("@") + P("this.")) * ident ** 0)
classid = upper ** 1 * (alpha + digit + P("_")) ** 0
clazz = capture("class", classid)
classdef = capture("keyword", P("class")) * blank ** 1 * capture("type_def", classid)
constant = capture("constant", B(".") * upper ** 1 * (upper + P("_")) ** 0 * ~(-alpha))
keyword = capture("keyword", -B(".") * word(*KEYWORDS))
reserved = capture("error", -B(".") * word(*RESERVED))
special = capture("special", any_of("true", "false", "null", "this"))
comment = capture("comment", any_of(span("###", "###"), span("#", eol)))
number = capture("number", any_of(float_number, hexadecimal, digit ** 1, word("Nan", "Infinity")))
operator = capture("operator", S("+-*!\\/%^#=<>;:,.?(){}[]"))
sq_string = span("'", "'", "\\")
dq_string = span('"', '"', P("\\"))
key = capture("key", any_of(P(":") * ident, ident * P(":"), (sq_string + dq_string) * P(":")))
javascript = sequence(capture("operator", P("`")), sub_lex(JAVASCRIPT_GRAMMAR, "`"), capture("operator", P("`")))

_rules: dict = {}
_SELF = LazyLexer(lambda: GRAMMAR)  # the interpolations are CoffeeScript, the lexer itself

_rules["all"] = any_of(
    number, key, Rule(_rules, "string"), comment, Rule(_rules, "regex"), operator, special, classdef, keyword,
    member, constant, clazz, reserved, Rule(_rules, "fdecl"), identifier, javascript,
)
_rules["string"] = any_of(
    capture("string", span("'''", "'''")), capture("string", sq_string), Rule(_rules, "dq_string"),
)
_rules["interpolation"] = (
    capture("operator", P("#")) * (-P("}") * (Rule(_rules, "all") + ANY)) ** 1
    * capture("operator", P("}")) * Rule(_rules, "dq_string_chunk")
)
_rules["dq_string_chunk"] = sequence(
    capture("string", scan_until_capture("dq_del", "\\", "#{")),
    any_of(capture("string", match_back("dq_del")), Rule(_rules, "interpolation") ** 0),
)
_rules["dq_string"] = capture("string", Cg(any_of('"""', '"'), "dq_del")) * Rule(_rules, "dq_string_chunk")
_rules["multi_re_del"] = capture("regex", P("///"))
_rules["multi_re_interpolation"] = sequence(
    capture("regex:operator", P("#{")), sub_lex(_SELF, "}"), capture("regex:operator", P("}")),
)
_rules["multi_re_chunk"] = capture("regex", scan_until(any_of("///", "#"))) * any_of(
    Rule(_rules, "multi_re_del"),
    Rule(_rules, "multi_re_interpolation") * Rule(_rules, "multi_re_chunk"),
    ~P("#") * sub_lex(_SELF, eol) * Rule(_rules, "multi_re_chunk"),
    EOS,
)
_rules["regex_modifiers"] = capture("special", lower ** 0)
_rules["single_line_re"] = sequence(
    capture("regex", P("/") * scan_until(any_of(eol, "/"), "\\") * P("/")),
    Rule(_rules, "regex_modifiers"),
)
_rules["regex"] = sequence(
    ~P("/"),
    last_token_matches(_ENDS_IN_NON_DIGIT),
    any_of(Rule(_rules, "multi_re_del") * Rule(_rules, "multi_re_chunk"), Rule(_rules, "single_line_re")),
    -(blank ** 0 * any_of(digit, alpha)),
)
_rules["fdecl"] = sequence(
    capture("fdecl", ident),
    ws,
    capture("operator", P("=")),
    ws,
    sequence(
        capture("operator", P("(")),
        any_of(
            identifier, -P(")") * operator, special, capture("whitespace", blank ** 1), number, Rule(_rules, "string"),
        ) ** 0,
        capture("operator", P(")")),
        ws,
    ) ** 0,
    capture("operator", any_of(P("->"), P("=>"))),
)

GRAMMAR = lexer(Rule(_rules, "all"))

# literate CoffeeScript: Markdown, whose blocks indented by a tab or four spaces are CoffeeScript
_LITERATE_CODE = sequence(
    line_start,
    ~any_of(P("\t"), P(" ") ** 4),
    sub_lex_match_time(GRAMMAR, scan_through_indented()),
)
LITERATE_GRAMMAR = lexer(compose(MARKDOWN_GRAMMAR, _LITERATE_CODE))


def tokenize(source: str) -> List[Token]:
    """The tokens of a CoffeeScript text, in order."""
    return GRAMMAR.tokens(source)


def tokenize_literate(source: str) -> List[Token]:
    """The tokens of a literate CoffeeScript text: Markdown with the indented blocks as CoffeeScript."""
    return LITERATE_GRAMMAR.tokens(source)
