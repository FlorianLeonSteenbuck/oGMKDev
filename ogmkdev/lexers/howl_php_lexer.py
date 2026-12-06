"""PHP, as Howl colours it, ported from Howl's lexer (howl/bundles/php/php_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The PHP is lexed by Howl's rules on the helpers of :mod:`ogmkdev.lexers.dsl`. :data:`GRAMMAR` is the PHP alone, which is
what Howl's sub-lexer of the PHP tags uses; :data:`EMBEDDED_GRAMMAR` is a file with HTML around the PHP tags, the HTML being
lexed by :mod:`ogmkdev.lexers.html_lexer`, as Howl composes it. The PHP mode is coloured by :mod:`ogmkdev.lexers.php_lexer`,
which also serves the parser; this module is Howl's own PHP.
"""

import re
from typing import List, Tuple

from .dsl import (ANY, EOS, Rule, alpha, any_of, blank, capture, compose, digit, eol, float_number, hexadecimal,
                  hexadecimal_float, lexer, match_back, octal, scan_until, sequence, span, sub_lex, upper, word)
from .html_lexer import GRAMMAR as HTML_GRAMMAR
from .peg import Cg, P, R, S, Subject, Token

PHP_KEYWORDS = (
    "__halt_compiler", "abstract", "and", "array", "as", "break", "bool", "callable", "case", "catch", "class",
    "clone", "const", "continue", "declare", "default", "die", "do", "echo", "else", "elseif", "empty", "enddeclare",
    "endfor", "endforeach", "endif", "endswitch", "endwhile", "eval", "exit", "extends", "final", "finally", "float",
    "for", "foreach", "function", "global", "goto", "if", "int", "implements", "include", "include_once", "instanceof",
    "insteadof", "interface", "isset", "list", "namespace", "new", "object", "or", "print", "private", "protected",
    "public", "require", "require_once", "return", "static", "string", "switch", "throw", "trait", "try", "unset", "use",
    "var", "while", "xor", "yield",
)

ident = (alpha + P("_") + P("$")) ** 1 * (alpha + digit + P("_")) ** 0
ident_name = (alpha + P("_")) * (alpha + digit + P("_")) ** 0  # the name of a heredoc or nowdoc marker
ws = capture("whitespace", blank)
identifier = capture("identifier", ident)
variable = capture("variable", P("$") * (alpha + P("_")) * (alpha + digit + P("_")) ** 0)
keyword = capture("keyword", word(*PHP_KEYWORDS))
operator = capture("operator", S("+-*/%=<>~&^|!(){}[];."))
# the ? of a nullable type or a ternary, not the ?> that ends the PHP code
nullable_mark = capture("operator", P("?") * -P(">"))
comment = capture("comment", any_of(any_of(P("//"), P("#")) * scan_until(eol), span("/*", "*/")))
binary_number = P("0b") * S("01") ** 1
php_float = any_of(float_number, digit ** 1 * (S("eE") * S("-+") ** 0 * digit ** 1))
number = capture("number", any_of(
    php_float, hexadecimal_float, hexadecimal, binary_number, octal, binary_number, R("19") * digit ** 0,
))
special = capture("special", word("NULL", "TRUE", "FALSE", "null", "true", "false"))
sq_string = capture("string", span("'", "'", "\\"))
php_start = capture("comment", P("<?") * P("php") ** -1)
constant = capture("constant", word(any_of("_", upper) ** 1 * any_of("_", upper, digit) ** 0))
clazz = capture("class", upper ** 1 * (alpha + digit + P("_")) ** 0)
string_key = sequence(capture("key", any_of(span("'", "'", "\\"), span('"', '"', "\\"))), ws ** 0, ~P("=>"))
functions = sequence(capture("keyword", "function"), ws ** 1, capture("fdecl", alpha ** 1))

rules: dict = {}
rules["all"] = any_of(
    comment, string_key, Rule(rules, "string"), Rule(rules, "heredoc"), Rule(rules, "nowdoc"), special, php_start,
    functions, variable, nullable_mark, operator, number, keyword, constant, clazz, identifier,
)
rules["string"] = sq_string + Rule(rules, "dq_string")
rules["dq_string"] = sequence(capture("string", P('"')), Rule(rules, "dq_string_chunk"), capture("string", P('"')))
rules["dq_string_chunk"] = capture("string", scan_until(any_of(P('"'), P("$"), P("{")), "\\")) * any_of(
    ~P('"'),
    Rule(rules, "interpolation") * Rule(rules, "dq_string_chunk"),
    capture("string", ANY) * Rule(rules, "dq_string_chunk"),
)
rules["interpolation"] = any_of(Rule(rules, "simple_interpolation"), Rule(rules, "complex_interpolation"))
rules["simple_interpolation"] = sequence(
    ~P("$"),
    variable,
    any_of(
        capture("operator", P("->")) * identifier,
        capture("operator", P("[")) * (number + identifier) * capture("operator", P("]")),
    ) ** -1,
)
rules["complex_interpolation"] = sequence(
    capture("operator", P("{")),
    ~P("$"),
    sequence(
        -P("}"),
        any_of(Rule(rules, "string"), special, operator, number, constant, variable, identifier, ANY),
    ) ** 1,
    capture("operator", P("}") ** 1),
)
rules["heredoc"] = sequence(Rule(rules, "heredoc_start"), Rule(rules, "heredoc_chunk"),
                            Rule(rules, "heredoc_end") ** 0)
rules["heredoc_start"] = sequence(
    capture("operator", P("<<<")),
    capture("string", P('"')) ** -1,
    capture("constant", Cg(ident_name, "hd_del")),
    capture("string", P('"')) ** -1,
)
rules["heredoc_chunk"] = capture(
    "string", scan_until(any_of(Rule(rules, "heredoc_end"), P("$"), P("{")), "\\"),
) * any_of(
    EOS,
    ~Rule(rules, "heredoc_end"),
    Rule(rules, "interpolation") * Rule(rules, "heredoc_chunk"),
    capture("string", ANY) * Rule(rules, "heredoc_chunk"),
)
# the closing marker may be indented (PHP 7.3 and up) and must end the identifier: SQLX is no end of SQL
rules["heredoc_end"] = (capture("string", eol) * capture("string", blank ** 1) ** -1
                        * capture("constant", match_back("hd_del")) * -(alpha + digit + P("_")))
rules["nowdoc"] = sequence(
    Rule(rules, "nowdoc_start"),
    capture("string", scan_until(Rule(rules, "nowdoc_end"), "\\")),
    Rule(rules, "nowdoc_end") ** 0,
)
rules["nowdoc_start"] = sequence(
    capture("operator", P("<<<")),
    capture("string", P("'")) ** -1,
    capture("constant", Cg(ident_name, "nd_del")),
    capture("string", P("'")) ** -1,
)
rules["nowdoc_end"] = (capture("string", eol) * capture("string", blank ** 1) ** -1
                       * capture("constant", match_back("nd_del")) * -(alpha + digit + P("_")))

GRAMMAR = lexer(Rule(rules, "all"))

# the PHP between the tags of a file with HTML around it: the tags are operators, the code is sub-lexed as PHP
embedded: dict = {}
embedded["expansion"] = sequence(
    capture("operator", P("<?") * P("php") ** -1),
    sub_lex(GRAMMAR, P("?>")),
    capture("operator", P("?>")) ** -1,
)
EMBEDDED_GRAMMAR = lexer(compose(HTML_GRAMMAR, Rule(embedded, "expansion")))


def tokenize(source: str) -> List[Token]:
    """The tokens of a PHP text, in order: the PHP alone."""
    return GRAMMAR.tokens(source)


def tokenize_embedded(source: str) -> List[Token]:
    """The tokens of a PHP file: the PHP between the tags, the HTML around them."""
    return EMBEDDED_GRAMMAR.tokens(source)


# Howl's php mode takes the PHP alone for a text that starts with a PHP tag (in its first 30 bytes), else the embedded
# PHP
_STARTS_WITH_TAG = re.compile(rb"[ \t\n\r\f\v]*<\?")


def tokenize_for(source: str) -> List[Token]:
    """The tokens of a PHP text as Howl's php mode lexes it: the PHP alone when the text starts with a PHP tag, else
    the file with HTML around its PHP tags."""
    if _STARTS_WITH_TAG.match(source.encode("utf-8")[:30]):
        return tokenize(source)
    return tokenize_embedded(source)


def interpolations(text: str) -> List[Tuple[int, int]]:
    """The stretches of the text of a heredoc that are PHP, as offsets in the text: where Howl's rule of an interpolation
    matches (``$name``, ``$name->member``, ``$name[key]``, ``{$expression}``). The text is walked as the rule of the text of a
    heredoc walks it: a backslash takes the character after it, so ``\\$name`` is text, and a ``$`` or ``{`` starts an
    interpolation where the rule matches."""
    subject = Subject(text)
    found: List[Tuple[int, int]] = []
    position, size = 0, len(text)
    while position < size:
        char = text[position]
        if char == "\\":
            position += 2
            continue
        if char in "${":
            end = rules["interpolation"].match(subject, position, [])
            if end > position:
                found.append((position, end))
                position = end
                continue
        position += 1
    return found
