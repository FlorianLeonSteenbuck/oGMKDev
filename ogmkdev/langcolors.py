"""One colour for every language of the program: the stripe on the tab of a file, and the stripe of the documentation of a
declaration, tell the language by it (the stripe of the other toasts is the colour of their kind: an error is red, a hint grey).

The table is data, with an entry for every page of :mod:`ogmkdev.langpages` (every language the program supports, the dialects of
SQL among them) and for the language of :mod:`ogmkdev.languages` that has no page (PyPy). Plain text has none: its tab has no
stripe. The colours are neither light nor dark: each stands out against the chrome of both modes (a test holds them to it), no
two are alike, and the languages that belong together are neighbours on the colour wheel: the dialects of SQL are warm and blue,
the JavaScript family yellow and orange, the style sheets purple and pink, the markup of the web red and brown.

A file is of the language that :func:`ogmkdev.languages.detect` says (EditorConfig's ``ogmkdev_language`` first), or, for the
languages that have a page but that the editor has no lexer for (Go, Rust ...), of the page whose extensions name the file.
"""

from __future__ import annotations

import os
from typing import Dict, Optional

from . import langpages, languages

TEXT = "text"  # the key of a file that is no language: it has no colour

COLORS: Dict[str, str] = {
    # the languages the files of the web are written in
    "php": "#6972BF", "python": "#1C7ECE", "pypy": "#46A483", "cython": "#968254",
    "ecmascript": "#E2BC28", "jsx": "#E28E28", "typescript": "#2AA2C0", "tsx": "#25A7A1", "coffeescript": "#836349",
    "html": "#E24D28", "mustache": "#8F523D", "twig": "#88B238", "jinja2": "#B2386F", "erb": "#8F3D41", "haml": "#B28B76",
    "jade": "#1CCEA2", "vue": "#38B275", "svelte": "#E22831",
    "css": "#9268DE", "scss": "#CC5C9F", "sass": "#B4184F", "less": "#315B9B",
    # the languages of the databases: SQL and its dialects
    "sql": "#E27228", "sql_mysql": "#187DB4", "sql_mariadb": "#A47146", "sql_mssql": "#C44558", "sql_postgresql": "#2A5FC0",
    "sql_oracle": "#B42018", "sql_apache_hive": "#CE991C",
    # the languages that are compiled or run on their own
    "go": "#36CBD3", "rust": "#A74C25", "zig": "#E9B85D", "ruby": "#CE1C40", "lua": "#2856E2", "moonscript": "#A44696",
    "dart": "#28AAE2", "nim": "#A79425", "pascal": "#8862A7", "lisp": "#3D8F56", "terraform": "#932AC0",
    # the files of data and of text
    "json": "#A0A446", "yaml": "#5EA446", "xml": "#C49145", "xsd": "#159943", "xslt": "#B55CCC", "svg": "#D8C44F",
    "markdown": "#628BA7", "baredown": "#759654", "gherkin": "#2AC05F",
}

# the extension of a file that the registry of languages has none for -> the page that speaks for it
_BY_EXTENSION: Dict[str, str] = {}
for _page in langpages.PAGES:
    for _extension in _page.extensions:
        _BY_EXTENSION.setdefault(_extension, _page.key)


def key_of(path: str, custom: Optional[Dict[str, str]] = None) -> str:
    """The language of a file as the key of the table: ``php``, ``sql_mysql`` (a dialect of SQL that its file names or that
    EditorConfig sets), ``mustache`` (a template layer is the language of its file), ``go``; ``text`` for what is none."""
    detection = languages.detect(path, custom)
    if detection.template:
        return detection.template
    if detection.language == "sql" and detection.dialect:
        dialect = f"sql_{detection.dialect.replace('-', '_')}"
        if dialect in COLORS:
            return dialect
    if detection.language != TEXT:
        return detection.language
    extension = os.path.basename(path).lower().rpartition(".")[2] if "." in os.path.basename(path) else ""
    return _BY_EXTENSION.get(extension, TEXT)


def color_of(key: str) -> str:
    """The colour of a language as ``#RRGGBB``; an empty text for plain text and for what the table does not know."""
    return COLORS.get(key, "")


def color_for(path: str, custom: Optional[Dict[str, str]] = None) -> str:
    """The colour of the language of a file (empty for plain text)."""
    return color_of(key_of(path, custom))


def css_class(key: str) -> str:
    """The style class that the widgets of a language carry (the toasts and the tabs): ``ogmkdev-lang-php``."""
    return f"ogmkdev-lang-{key}"
