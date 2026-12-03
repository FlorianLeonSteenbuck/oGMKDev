"""Mail messages (mail-mode), ported from Howl's lexer (howl/bundles/mail-mode/mail_lexer.moon, MIT, see
THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
The quoted lines are lexed again for the markup of the mail, and the header block of a message is lexed on its own.
"""

from typing import List

from .dsl import (B, alpha, any_of, blank, capture, complement, digit, eol, lexer, line_start, scan_to, scan_until,
                  separate, space, sequence, sub_lex_by_inline)
from .peg import Pattern, P, S, Token

# mail markup conventions
bold = capture("strong", P("*") * complement("*") ** 1 * "*")
emphasis = capture("emphasis", P("_") * complement("_") ** 1 * "_")
reference = capture("mail_ref", P("[") * digit ** 1 * "]")
link = capture("mail_link", P("http") * P("s") ** -1 * "://" * scan_until(blank + eol))

mail_markup = any_of(separate(any_of(bold, emphasis)), reference, link)

# mail headers / preamble
end_of_preamble = B(eol) * (eol + "-")
header_key = alpha * any_of(alpha, "-") ** 1 * ":"

preamble = sequence(
    ~((header_key * scan_to(eol)) ** 2),
    sub_lex_by_inline("embedded", end_of_preamble, any_of(
        capture("keyword", P("Subject:")) * space ** 1 * capture("h1", scan_until(eol)),
        capture("keyword", header_key) * scan_until(eol),
    )),
)


def quote_pattern(start: str, level: int) -> Pattern:
    """A quoted line: its marker, and the markup of the rest of the line (Howl's quote_pattern)."""
    style = f"mail_level_{level}"
    return capture(style, start) * sub_lex_by_inline(style, scan_until(eol), mail_markup)


quoted = line_start * any_of(
    quote_pattern(">>>>", 4),
    quote_pattern(">>>", 3),
    quote_pattern(">>    ", 3),
    quote_pattern(">>", 2),
    quote_pattern(">           ", 4),
    quote_pattern(">        ", 3),
    quote_pattern(">    ", 2),
    quote_pattern(">", 1),
    quote_pattern("    ", 1),
)

# comments and signature
signature = capture("comment", sequence(line_start, "--", eol, scan_until(eol * eol)))
comment = capture("comment", line_start * "-" * S("-=") * scan_until(eol))

GRAMMAR = lexer(any_of(quoted, preamble, signature, comment, mail_markup))


def tokenize(source: str) -> List[Token]:
    """The tokens of a mail message, in order."""
    return GRAMMAR.tokens(source)
