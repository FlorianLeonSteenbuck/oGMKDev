"""Markdown, ported from Howl's lexer (howl/bundles/markdown/markdown_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The headings, emphasis, links and references, block quotes, list items, rules, the preamble of a document and the code are
lexed by Howl's rules on the helpers of :mod:`ogmkdev.lexers.dsl`. The code of a fenced block is lexed by the lexer of the
mode that its fence names, as Howl's sub_lex by mode name does (see :mod:`ogmkdev.lexers.modes`).
"""

from typing import List, Optional

from .dsl import (alpha, any_of, blank, capture, complement, digit, eol, lexer, line_start, paired, scan_until, sequence,
                  space, sub_lex_by_pattern)
from .modes import lexer_for_mode
from .peg import B, P, Pattern, S, Token


def _para_pair(start: str, stop: Optional[str] = None) -> Pattern:
    """The text between two delimiters, which does not run over a blank line (Howl's para_pair)."""
    stop = start if stop is None else stop
    return P(start) * scan_until(any_of(P(stop), eol * eol)) * P(stop)


not_escaped = -B("\\")
emp_start = -B(1) + B(space)

h1 = line_start * any_of(
    capture("h1", P("#") * scan_until(eol)),
    sequence(capture("h1", scan_until(eol)), capture("whitespace", eol), capture("operator", P("=") ** 1) * ~eol),
)
h2 = line_start * any_of(
    capture("h2", P("##") * scan_until(eol)),
    sequence(capture("h2", scan_until(eol)), capture("whitespace", eol), capture("operator", P("-") ** 1) * ~eol),
)
h3 = capture("h3", line_start * P("###") * scan_until(eol))

emphasis = emp_start * capture("emphasis", any_of(_para_pair("*"), _para_pair("_")))
strong = emp_start * capture("strong", any_of(_para_pair("**"), _para_pair("__")))

link = not_escaped * sequence(
    capture("operator", P("!")) ** -1,
    capture("link_label", _para_pair("[", "]")),
    any_of(
        sequence(
            capture("link_url", P("(") * scan_until(S(") \t"))),
            (blank ** 1 * capture("string", _para_pair('"')) * blank ** 0) ** -1,
            capture("link_url", P(")")),
        ),
        _para_pair("(", ")"),
        capture("link_url", P(" ") ** -1 * _para_pair("[", "]")),
    ) ** -1,
)

ref_def = sequence(
    line_start,
    blank ** -3,
    capture("link_label", _para_pair("[", "]")),
    P(":") * blank ** 1,
    capture("link_url", complement(space) ** 1),
    (space ** 1 * capture("string", any_of(_para_pair('"'), _para_pair("'"), _para_pair("(", ")")))) ** -1,
)

fenced_code_block = sequence(
    not_escaped,
    capture("operator", P("```")),
    sub_lex_by_pattern(alpha ** 1, "special", "```", lexer_for_mode),
    capture("operator", P("```")) ** -1,
)

code = not_escaped * capture("embedded", any_of(
    paired("```"),
    _para_pair("``"),
    _para_pair("`"),
    line_start * (blank ** 4 + P("\t")) * scan_until(eol),
))

block_quote = capture("operator", line_start * P(">"))

list_item = capture("operator", sequence(line_start, blank ** -3, any_of(digit ** 1 * P("."), S("*-+")), ~blank))

h_rule = capture("number", line_start * (S("-*_") * P(" ") ** 0) ** 1 * ~eol)

preamble_def = sequence(
    capture("key", alpha ** 1 * P(":")),
    capture("string", scan_until(eol)),
    capture("special", eol),
)
preamble = line_start * sequence(
    capture("special", P("---") * eol),
    preamble_def ** 1,
    capture("special", P("---")),
    capture("whitespace", eol),
)

GRAMMAR = lexer(any_of(
    preamble, h_rule, block_quote, list_item, h3, h2, h1, strong, emphasis, ref_def, link, fenced_code_block, code,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Markdown text, in order."""
    return GRAMMAR.tokens(source)
