"""Ruby, ported from Howl's lexer (howl/bundles/ruby/ruby_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The rules that refer to each other (strings with interpolation, regular expressions, heredocs, word lists) are kept in a
dictionary, as the grammar of Howl's lexer. A delimiter that depends on the text (%q(...), %r{...}, the marker of a
heredoc) is a group, which the closing part matches back.
"""

from typing import Any, Dict, List

from .dsl import (ANY, B, alpha, any_of, blank, capture, complement, digit, eol, lexer, lower, match_back, match_until,
                  paired, Rule, scan_until, scan_until_capture, sequence, space, span, upper, word, xdigit)
from .peg import Cc, Cg, P, Pattern, R, S, Token

RUBY_PAIRS = {"(": ")", "{": "}", "[": "]"}
# Howl's del_style: the delimiters of the literals are operators
DEL = "operator"


def capture_pair_as(name: str) -> Pattern:
    """An opening bracket, and the group ``name`` that holds the closing bracket which goes with it."""
    return any_of([P(opening) * Cg(Cc(closing), name) for opening, closing in RUBY_PAIRS.items()])


keyword = capture("keyword", -B(".") * word(
    "BEGIN", "END", "alias", "and", "begin", "break", "case",
    "class", "def", "defined?", "do", "else", "elsif", "end",
    "ensure", "false", "for", "if", "in", "module", "next",
    "nil", "not", "or", "redo", "rescue", "retry", "return",
    "self", "super", "then", "true", "undef", "unless", "until",
    "when", "while", "yield", "__FILE__", "__LINE__",
))
special = capture("special", word("private", "protected", "public"))

embedded_doc = sequence(
    capture("whitespace", eol),
    capture("keyword", "=begin") * ~space,
    capture("comment", scan_until(eol * "=end")),
    capture("whitespace", eol),
    capture("keyword", "=end") * ~space,
)
comment = capture("comment", P("#") * scan_until(eol))
operator = capture("operator", S("+-*/%!~&\\^=<>;:,.(){}[]|?"))
ident = (alpha + "_") ** 1 * (alpha + digit + S("_?!")) ** 0
symbol = capture("symbol", any_of(
    -B(":") * P(":") * S("@$") ** -1 * (ident + S("+-/*")),
    ident * P(":") * ~(-P(":")),
))
identifier = capture("identifier", ident)
member = capture("member", P("@") * P("@") ** -1 * ident ** 1)
global_var = capture("global", P("$") * (ident ** 1 + S("/_?$`'") + R("09")))
constant = capture("constant", upper ** 1 * (upper + digit + "_") ** 0 * -~lower)
type_p = upper ** 1 * (alpha + digit + "_") ** 0
type_token = capture("type", type_p)
fdecl = (
    capture("keyword", "def")
    * capture("whitespace", space ** 1)
    * capture("fdecl", complement(any_of(space, "(")) ** 1)
)
type_def = sequence(
    capture("keyword", any_of("class", "module")),
    capture("whitespace", blank ** 1),
    capture("type_def", type_p),
    sequence(capture("operator", "::"), capture("type_def", type_p)) ** 0,
)

# numbers
hex_digit_run = xdigit ** 1 * (P("_") * xdigit ** 1) ** 0
hexadecimal_number = (
    P("0") * S("xX") * hex_digit_run ** 1 * (P(".") * hex_digit_run ** 1) ** 0 * (S("pP") * S("-+") ** 0 * xdigit ** 1) ** 0
)
oct_digit_run = R("07") ** 1 * (P("_") * R("07") ** 1) ** 0
octal_number = P("0") * S("oO") ** -1 * oct_digit_run ** 1
binary_digit_run = S("01") ** 1 * (P("_") * S("01") ** 1) ** 0
binary_number = P("0") * S("bB") ** -1 * binary_digit_run ** 1
digit_run = digit ** 1 * (P("_") * digit ** 1) ** 0
float_number_ruby = digit_run ** 1 * "." * digit_run ** 1
integer = digit_run ** 1
char = P("?") * (P("\\") * alpha * "-") ** 0 * alpha
number = capture("number", any_of(
    octal_number,
    hexadecimal_number,
    binary_number,
    char,
    (float_number_ruby + integer) * (S("eE") * P("-") ** 0 * digit ** 1) ** 0,
))

sq_string = any_of(
    capture("string", span("'", "'", "\\")),
    capture(DEL, P("%q") * capture_pair_as("sq_del"))
    * capture("string", scan_until_capture("sq_del", "\\"))
    * capture(DEL, ANY),
    capture(DEL, P("%q")) * paired(ANY, "\\", DEL, "string"),
)

rules: Dict[str, Any] = {}

rules["all"] = any_of(
    number, symbol, Rule(rules, "string"), Rule(rules, "regex"), comment, Rule(rules, "wordlist"), embedded_doc,
    Rule(rules, "heredoc"), operator, fdecl, type_def, member, keyword, special, constant, type_token, global_var,
    identifier,
)
rules["string"] = sq_string + Rule(rules, "dq_string")
rules["interpolation_base"] = any_of(
    number, symbol, Rule(rules, "string"), Rule(rules, "regex"), Rule(rules, "wordlist"), operator, member, keyword,
    constant, type_token, global_var, identifier,
)
rules["interpolation_block"] = (
    capture("operator", "{") * (-P("}") * (Rule(rules, "interpolation_base") + ANY)) ** 0 * capture("operator", "}")
)
rules["interpolation"] = capture("operator", "#") * any_of(
    Rule(rules, "interpolation_block"), member, global_var,
)

rules["dq_string_start"] = any_of(
    capture("string", Cg(S('"`'), "del")),
    capture(DEL, P("%") * any_of(
        S("Qx") * any_of(capture_pair_as("del"), Cg(ANY, "del")),
        capture_pair_as("del"),
    )),
)
rules["dq_string_end"] = any_of(
    capture("string", S('"`')),
    capture(DEL, match_back("del")),
)
rules["dq_string_chunk"] = capture("string", scan_until_capture("del", "\\", "#")) * any_of(
    Rule(rules, "dq_string_end"),
    Rule(rules, "interpolation") * Rule(rules, "dq_string_chunk"),
    (capture("string", "#") * Rule(rules, "dq_string_chunk")) ** -1,
)
rules["dq_string"] = Rule(rules, "dq_string_start") * Rule(rules, "dq_string_chunk") * Rule(rules, "dq_string_end") ** 0

# a slash starts a regular expression where it is followed by the closing slash on the same line
rules["regex_start"] = any_of(
    sequence(~(P("/") * complement(eol + "/") ** 0 * P("/")), capture("regex", Cg("/", "re_del"))),
    capture(DEL, P("%r") * any_of(capture_pair_as("re_del"), Cg(ANY, "re_del"))),
)
rules["regex_end"] = any_of(capture("regex", "/"), capture(DEL, match_back("re_del")))
rules["regex_chunk"] = capture("regex", scan_until_capture("re_del", "\\", "#", "\n")) * any_of(
    Rule(rules, "regex_end"),
    Rule(rules, "interpolation") * Rule(rules, "regex_chunk"),
    (capture("regex", "#") * Rule(rules, "regex_chunk")) ** -1,
)
rules["regex_modifiers"] = capture("special", lower ** 0)
# a slash that is followed by an operator or a word is a division, not a regular expression
rules["regex_continuation"] = -(~sequence(
    blank ** 0,
    any_of(digit, ~alpha * -any_of("or", "and", "unless", "if", "then")),
))
rules["regex"] = (
    Rule(rules, "regex_start") * Rule(rules, "regex_chunk") * Rule(rules, "regex_modifiers") * Rule(rules, "regex_continuation")
)

rules["heredoc_end"] = capture("string", eol) * S(" \t") ** 0 * capture("constant", match_back("hd_del"))
rules["heredoc_chunk"] = capture("string", scan_until(Rule(rules, "heredoc_end") + "#", "\\")) * any_of(
    Rule(rules, "interpolation") * Rule(rules, "heredoc_chunk"),
    (capture("string", "#") * Rule(rules, "heredoc_chunk")) ** -1,
)
rules["heredoc_tail"] = match_until(
    eol,
    Rule(rules, "all") + capture("whitespace", S(" \t") ** 1) + capture("default", ANY),
)
rules["heredoc_sq"] = (
    capture("constant", P("'") * Cg(scan_until("'"), "hd_del") * P("'"))
    * Rule(rules, "heredoc_tail")
    * capture("string", scan_until(Rule(rules, "heredoc_end")))
)
rules["heredoc_dq"] = (
    capture("constant", S('`"') * Cg(scan_until(S('`"')), "hd_del") * S('`"'))
    * Rule(rules, "heredoc_tail")
    * Rule(rules, "heredoc_chunk")
)
rules["heredoc_bare"] = (
    capture("constant", Cg(scan_until(space + S(",.")), "hd_del"))
    * Rule(rules, "heredoc_tail")
    * Rule(rules, "heredoc_chunk")
)
rules["heredoc"] = sequence(
    capture("operator", "<<"),
    ~complement(space),
    -P("self") * capture("constant", S("-~")) ** -1,
    any_of(Rule(rules, "heredoc_sq"), Rule(rules, "heredoc_dq"), Rule(rules, "heredoc_bare")),
    Rule(rules, "heredoc_end") ** 0,
    # cancels the markers of any heredoc that surrounds this one
    Cg("", "hd_del"),
)

rules["wordlist_start"] = capture(DEL, P("%w") * any_of(capture_pair_as("wl_del"), Cg(ANY, "wl_del")))
rules["wordlist_end"] = capture(DEL, match_back("wl_del"))
rules["wordlist_chunk"] = -match_back("wl_del") * any_of(
    capture("whitespace", S(" \t") ** 1),
    capture("string", complement(S(" \t") + match_back("wl_del")) ** 1),
)
rules["wordlist"] = Rule(rules, "wordlist_start") * Rule(rules, "wordlist_chunk") ** 0 * Rule(rules, "wordlist_end")

GRAMMAR = lexer(rules["all"])


def tokenize(source: str) -> List[Token]:
    """The tokens of a Ruby text, in order."""
    return GRAMMAR.tokens(source)
