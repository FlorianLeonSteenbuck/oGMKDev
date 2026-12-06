"""Diagnostics for the editor, built from the language modules.

Checks and their default severities:

* PHP heredoc and nowdoc errors (``heredoc-*``, error); PHP syntax errors (``php-syntax``, error;
  ``php-lexical`` for a malformed token);
* PHP features newer than the file's PHP version, per feature (``php-<feature>``, error),
  library functions and classes (``php-function``, ``php-class``, warning);
* ECMAScript, JSX, TypeScript and TSX lexical and syntax errors (``js-lexical``, ``js-syntax``,
  error);
* BareDown unclosed code blocks (``baredown-fence``, warning);
* JSON syntax (``json-syntax``, error); XML well-formedness for XML and SVG (``xml-syntax``, error);
  duplicate ``id`` values in XML, SVG and HTML (``duplicate-id``, warning); unbalanced braces in CSS,
  SCSS and LESS (``css-braces``, error);
* SQL ``ENGINE`` checks (``sql-unknown_engine`` warning, ``sql-not_supported`` warning).

A PHP file can hold parts in other languages (the text of a heredoc named SQL, HTML, JSON ..., see :mod:`ogmkdev.injection`).
Each part is checked as a file of its language is, with the PHP in it (``$name``, ``{$expression}``) made names of the same
length; what is found in a part is reported at its line of the file, and nothing is reported at the PHP of the part.

Severities are configurable per check in EditorConfig: ``ogmkdev_diagnostic_<code>`` with the
values ``error``, ``warning``, ``hint`` or ``off`` (dashes become underscores, for example
``ogmkdev_diagnostic_php_match = off``). ``ogmkdev_diagnostics = off`` disables all checks.
Every diagnostic has a 1-based line and column.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple

from . import baredown, heredoc, injection, markup, php_features, sql, standards
from .editorconfig import EditorSettings
from .languages import Detection
from .parsers import javascript as jsparser
from .parsers import php as phpparser

# the languages that the JavaScript parser checks: JSX is read in ecmascript, jsx and tsx,
# TypeScript types in typescript and tsx
JAVASCRIPT_LANGUAGES = ("ecmascript", "jsx", "typescript", "tsx")

SEVERITIES = ("error", "warning", "hint", "off")

# the line that a message of a check names ("duplicate id 'a' (first at line 3)"), which is a line of the part
_FIRST_AT = re.compile(r"(first at line )(\d+)")

# what an error hint underlines at its column: a name, with the $ of a PHP variable
_IDENTIFIER = re.compile(r"\$?\w*")


@dataclass(frozen=True)
class Diagnostic:
    line: int
    column: int
    severity: str        # error | warning | hint
    code: str
    message: str


def _position(text: str, offset: int):
    line = text.count("\n", 0, offset) + 1
    column = offset - (text.rfind("\n", 0, offset) + 1) + 1
    return line, column


def hint_span(line_text: str, column: int) -> Tuple[int, int]:
    """The columns (1-based, end exclusive) an error hint underlines: the identifier at the column."""
    start = max(1, column)
    match = _IDENTIFIER.match(line_text, start - 1)
    width = len(match.group(0)) if match else 0
    return start, start + max(1, width)


def hint_place(lines: List[str], number: int, column: int) -> Tuple[int, int, int]:
    """The line and the columns (1-based, end exclusive) that the hint of a finding at ``column`` of line ``number`` underlines in the
    editor, ``lines`` being the text split at its line breaks. A hint stays inside the text, since Howl takes no mark beyond its end: a
    finding at the end of the text (a missing ';' at the end of the file) is shown on the last character that is there, and the
    empty line after the final line break has none, so the hint goes to the last line before it that has some."""
    if number == len(lines):
        while number > 1 and not lines[number - 1].rstrip("\r"):
            number -= 1
            column = len(lines[number - 1].rstrip("\r"))
        column = min(column, max(1, len(lines[number - 1].rstrip("\r"))))
    start, end = hint_span(lines[number - 1], column)
    return number, start, end


def severity_setting(custom: Dict[str, str], code: str, default: str) -> str:
    value = custom.get("ogmkdev_diagnostic_" + code.replace("-", "_"), "").strip().lower()
    return value if value in SEVERITIES else default


def analyze(text: str, detection: Detection, settings: Optional[EditorSettings] = None) -> List[Diagnostic]:
    custom = dict(settings.custom) if settings is not None else {}
    if custom.get("ogmkdiagnostics", custom.get("ogmkdev_diagnostics", "on")).strip().lower() == "off":
        return []
    found = _checks(text, detection)
    if detection.template is None:
        found += _part_checks(text, detection)
    if settings is not None:
        for line, column, code, default, message in standards.problems(text, settings):
            found.append(Diagnostic(line, column, default, code, message))
    resolved: List[Diagnostic] = []
    for item in found:
        severity = severity_setting(custom, item.code, item.severity)
        if severity != "off":
            resolved.append(replace(item, severity=severity))
    return sorted(resolved, key=lambda d: (d.line, d.column, d.code))


def _part_checks(text: str, detection: Detection) -> List[Diagnostic]:
    """What the checks of each part of the file that is written in another language find, at the lines of the file. The part is
    read with the PHP in it made names (digits for JSON, which has no names), so a text with interpolations is a text of its
    language; what the check finds at such a name is not a finding about the language, and is left out."""
    found: List[Diagnostic] = []
    for region in injection.regions(text, detection.language):
        body = region.text(text, "1" if region.language == "json" else "x")
        starts = [0]
        for row in body.split("\n"):
            starts.append(starts[-1] + len(row) + 1)
        part = Detection(region.language, region.dialect, None, "part")
        for item in _checks(body, part):
            offset = region.start + starts[item.line - 1] + item.column - 1 if 0 < item.line <= len(starts) - 1 else -1
            if offset >= 0 and not region.contains(offset):
                continue
            shift = region.line - 1
            message = _FIRST_AT.sub(lambda match, by=shift: f"{match.group(1)}{int(match.group(2)) + by}", item.message)
            found.append(replace(item, line=item.line + shift, message=message))
    return found


def _checks(text: str, detection: Detection) -> List[Diagnostic]:
    """The checks of the language of a text, without the coding standards and before the severities are applied."""
    found: List[Diagnostic] = []
    if detection.language == "php" and detection.template is None:
        scan = heredoc.scan(text)
        for error in scan.errors:
            line, column = _position(text, error.offset)
            found.append(Diagnostic(line, column, "error", f"heredoc-{error.code}", error.message))
        if not scan.errors:  # a broken heredoc is reported above; the rest of the file is not read
            try:
                phpparser.parse(text)
            except phpparser.ParseError as error:
                code = "php-lexical" if error.lexical else "php-syntax"
                found.append(Diagnostic(error.line, error.column, "error", code, error.message))
            except RecursionError:
                pass  # nested deeper than the recursive parser goes: no verdict
        for finding in php_features.findings_above(text, detection.dialect or "8.6"):
            if finding.kind == "feature":
                code, default = f"php-{finding.feature}", "error"
            else:
                code, default = f"php-{finding.kind}", "warning"
            found.append(Diagnostic(finding.line, finding.column, default, code, finding.message))
    if detection.language in JAVASCRIPT_LANGUAGES:
        try:
            jsparser.parse(text, typed=detection.language in ("typescript", "tsx"),
                           jsx=detection.language != "typescript")
        except jsparser.ParseError as error:
            code = "js-lexical" if error.lexical else "js-syntax"
            found.append(Diagnostic(error.line, error.column, "error", code, error.message))
        except RecursionError:
            pass  # nested deeper than the recursive parser goes: no verdict
    if detection.template is None:  # templated files (Mustache, Twig) are not checked as plain markup
        if detection.language == "json":
            for line, column, message in markup.json_problems(text):
                found.append(Diagnostic(line, column, "error", "json-syntax", message))
        if detection.language in markup.XML_LANGUAGES:
            for line, column, message in markup.xml_problems(text):
                found.append(Diagnostic(line, column, "error", "xml-syntax", message))
        if detection.language in markup.MARKUP_LANGUAGES:
            for line, column, message in markup.duplicate_id_problems(text):
                found.append(Diagnostic(line, column, "warning", "duplicate-id", message))
        if detection.language in ("css", "scss", "less"):
            for line, column, message in markup.braces_problems(text, line_comments=detection.language != "css"):
                found.append(Diagnostic(line, column, "error", "css-braces", message))
    if detection.language == "baredown":
        for line, message in baredown.problems(text):
            found.append(Diagnostic(line, 1, "warning", "baredown-fence", message))
    if detection.language == "sql":
        dialect = detection.dialect or "generic"
        for clause in sql.engine_clauses(text, dialect):
            if clause.problem is None:
                continue
            line, column = _position(text, clause.offset)
            if clause.problem == "unknown_engine":
                message = f"unknown storage engine '{clause.name}' for {dialect}"
            else:
                message = f"ENGINE={clause.name} is a MySQL/MariaDB table option; {dialect} does not support it"
            found.append(Diagnostic(line, column, "warning", f"sql-{clause.problem}", message))
    return found


def summary(diagnostics: List[Diagnostic]) -> str:
    if not diagnostics:
        return "no diagnostics"
    errors = sum(1 for d in diagnostics if d.severity == "error")
    warnings = sum(1 for d in diagnostics if d.severity == "warning")
    first = diagnostics[0]
    return f"{errors} error(s), {warnings} warning(s); first: line {first.line}: {first.message}"
