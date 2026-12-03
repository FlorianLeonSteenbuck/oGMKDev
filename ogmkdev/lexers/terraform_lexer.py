"""Terraform (HCL), ported from Howl's lexer (howl/bundles/terraform/terraform_lexer.moon, MIT, see THIRD_PARTY_NOTICES.md).

The rules are the ones of the Howl lexer on the helpers of :mod:`ogmkdev.lexers.dsl`; the styles are Howl's own names.
"""

from typing import List

from .dsl import (ANY, alnum, alpha, any_of, blank, capture, digit, eol, float_number, hexadecimal, lexer, match_back,
                  scan_until, sequence, span, word)
from .peg import Cg, P, S, Token

whitespace = capture("whitespace", blank ** 1)

line_comment = capture("comment", any_of(P("//") * scan_until(eol), P("#") * scan_until(eol)))
block_comment = capture("comment", span("/*", "*/"))
comment = any_of(line_comment, block_comment)

keyword = capture("keyword", word(
    "resource", "data", "variable", "output", "locals", "provider", "module",
    "terraform", "required_providers", "required_version", "backend",
    "moved", "import", "check", "for_each", "count", "depends_on",
    "lifecycle", "provisioner", "connection",
))

# the built-in functions: they are only functions where an opening parenthesis follows them
builtin_function_names = [
    "abs", "can", "ceil", "chomp", "chunklist", "cidrhost", "cidrnetmask",
    "cidrsubnet", "coalesce", "coalescelist", "compact", "concat", "contains",
    "csvdecode", "dirname", "distinct", "element", "file", "fileexists",
    "fileset", "flatten", "floor", "format", "formatdate", "formatlist",
    "indent", "index", "join", "jsondecode", "jsonencode", "keys", "length",
    "log", "lookup", "lower", "map", "matchkeys", "max", "md5", "merge",
    "min", "nonsensitive", "parseint", "pathexpand", "pow", "range", "regex",
    "regexall", "replace", "reverse", "rsadecrypt", "sensitive", "setintersection",
    "setproduct", "setsubtract", "setunion", "sha1", "sha256", "sha512",
    "signum", "slice", "sort", "split", "strrev", "substr", "sum", "templatefile",
    "textdecodebase64", "textencodebase64", "timeadd", "timestamp", "title",
    "tolist", "tomap", "tonumber", "toset", "tostring", "transpose", "trim",
    "trimprefix", "trimspace", "trimsuffix", "try", "upper", "urlencode",
    "uuid", "uuidv5", "values", "yamldecode", "yamlencode", "zipmap",
]
builtin_function = capture("function", word(builtin_function_names)) * ~(blank ** 0 * P("("))
boolean = capture("constant", word("true", "false", "null"))

number = capture("number", any_of(float_number, hexadecimal, digit ** 1))

raw_identifier_pattern = (alpha + "_") * (alnum + S("_-")) ** 0
identifier = capture("identifier", raw_identifier_pattern)
variable_ref = capture("variable", P("var.") * raw_identifier_pattern)
local_ref = capture("variable", P("local.") * raw_identifier_pattern)
data_ref = capture("variable", P("data.") * raw_identifier_pattern * P(".") * raw_identifier_pattern)
# the name of the resource is not a token of its own: only the dot between the type and the name is
resource_ref = raw_identifier_pattern * capture("variable", ".") * raw_identifier_pattern
module_ref = capture("variable", P("module.") * raw_identifier_pattern)

function_call = capture("function", word(builtin_function_names)) * blank ** 0 * capture("operator", "(")

interpolation_content = any_of(variable_ref, local_ref, data_ref, module_ref, resource_ref, function_call, identifier)
interpolation = capture("operator", "${") * interpolation_content * capture("operator", "}")
string_content = any_of(
    interpolation,
    capture("string", (ANY - S('"\\${')) ** 1),
    capture("string", P("\\\\") * ANY),
)
string = capture("string", P('"')) * string_content ** 0 * capture("string", P('"'))

# a heredoc ends with a line that repeats its delimiter
heredoc_delimiter_capture = Cg((alpha + "_") ** 1, "heredoc_delimiter")
heredoc_start = P("<<") * heredoc_delimiter_capture
heredoc_content = scan_until(eol * match_back("heredoc_delimiter"))
heredoc = capture("string", sequence(
    heredoc_start, scan_until(eol), eol, heredoc_content, eol * match_back("heredoc_delimiter"),
))

# an attribute name is an identifier that is followed by an equals sign
attribute = capture("identifier", raw_identifier_pattern * ~(blank ** 0 * P("=")))

operator = capture("operator", any_of(
    "==", "!=", "<=", ">=", "&&", "||", "=>", S("={}[]().;,<>!+-*/%?:"),
))

GRAMMAR = lexer(any_of(
    whitespace, comment, keyword, boolean, number, string, heredoc, attribute, variable_ref, local_ref, data_ref,
    module_ref, resource_ref, builtin_function, function_call, operator, identifier,
))


def tokenize(source: str) -> List[Token]:
    """The tokens of a Terraform text, in order."""
    return GRAMMAR.tokens(source)
