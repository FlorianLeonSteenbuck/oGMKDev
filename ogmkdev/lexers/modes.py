"""The lexers of Howl's modes, by the name of the mode.

A Howl lexer sub-lexes a text by the name of the mode that lexes it (Howl's sub_lex by mode name): the Ruby of an ERB tag,
the JavaScript of a Jade line, the language that the fence of a Markdown code block names. Those names are looked up here.
A mode with a lexer here lexes its text with it; a mode without one leaves its text embedded, as in Howl.
"""

from __future__ import annotations

import importlib
import re
from typing import Any, Dict, Optional, Tuple

# the mode name -> (module of the lexer, the name of the lexer in that module); a module is imported when it is looked up
_LEXERS: Dict[str, Tuple[str, str]] = {
    "baredown": ("baredown_lexer", "GRAMMAR"),
    "c": ("c_lexer", "GRAMMAR"),
    "coffeescript": ("coffeescript_lexer", "GRAMMAR"),
    "css": ("css_lexer", "GRAMMAR"),
    "cython": ("cython_lexer", "GRAMMAR"),
    "dart": ("dart_lexer", "GRAMMAR"),
    "gherkin": ("cucumber_lexer", "GRAMMAR"),
    "go": ("go_lexer", "GRAMMAR"),
    "haml": ("haml_lexer", "GRAMMAR"),
    "html": ("html_lexer", "GRAMMAR"),
    "jade": ("jade_lexer", "GRAMMAR"),
    "javascript": ("howl_javascript_lexer", "GRAMMAR"),
    "lisp": ("lisp_lexer", "GRAMMAR"),
    "litcoffeescript": ("coffeescript_lexer", "LITERATE_GRAMMAR"),
    "lua": ("lua_lexer", "GRAMMAR"),
    "mail-mode": ("mail_lexer", "GRAMMAR"),
    "markdown": ("markdown_lexer", "GRAMMAR"),
    "moonscript": ("moonscript_lexer", "GRAMMAR"),
    "nim": ("nim_lexer", "GRAMMAR"),
    "pascal": ("pascal_lexer", "GRAMMAR"),
    "php": ("howl_php_lexer", "GRAMMAR"),
    "python": ("howl_python_lexer", "GRAMMAR"),
    "ruby": ("ruby_lexer", "GRAMMAR"),
    "rust": ("rust_lexer", "GRAMMAR"),
    "terraform": ("terraform_lexer", "GRAMMAR"),
    "typescript": ("howl_typescript_lexer", "GRAMMAR"),
    "yaml": ("yaml_lexer", "GRAMMAR"),
    "zig": ("zig_lexer", "GRAMMAR"),
}


def lexer_for_mode(name: str) -> Optional[Any]:
    """The lexer of the Howl mode of that name, or None when the mode has no lexer here."""
    found = _LEXERS.get(name)
    if found is None:
        return None
    module_name, attribute = found
    return getattr(importlib.import_module("." + module_name, __package__), attribute)


# the Howl mode of each file extension of the modes above (Howl's mode.for_extension)
_EXTENSIONS: Dict[str, str] = {
    "bd": "baredown", "baredown": "baredown",
    "c": "c", "cc": "c", "cpp": "c", "cxx": "c", "c++": "c", "h": "c", "hh": "c", "hpp": "c", "hxx": "c", "h++": "c",
    "coffee": "coffeescript", "litcoffee": "litcoffeescript",
    "css": "css", "scss": "css", "sass": "css", "less": "css",
    "feature": "gherkin",
    "pyx": "cython", "pxd": "cython",
    "dart": "dart",
    "erb": "erb", "rhtml": "erb",
    "go": "go",
    "haml": "haml",
    "htm": "html", "html": "html", "shtm": "html", "shtml": "html", "svelte": "html", "vue": "html", "xhtml": "html",
    "jade": "jade",
    "js": "javascript", "jsfl": "javascript", "jsm": "javascript", "es": "javascript",
    "j2": "jinja2", "jinja": "jinja2", "jinja2": "jinja2",
    "cl": "lisp", "el": "lisp", "lisp": "lisp", "hy": "lisp", "sch": "lisp", "scm": "lisp", "sld": "lisp", "sls": "lisp",
    "ss": "lisp",
    "lua": "lua", "luacheckrc": "lua",
    "eml": "mail-mode", "mbox": "mail-mode", "mbx": "mail-mode",
    "md": "markdown", "mdc": "markdown", "markdown": "markdown",
    "moon": "moonscript",
    "nim": "nim", "nims": "nim", "nimble": "nim",
    "pas": "pascal", "pp": "pascal", "p": "pascal", "dpk": "pascal", "dpr": "pascal", "lpr": "pascal",
    "php": "php", "php3": "php", "php4": "php", "phtml": "php",
    "py": "python", "pyw": "python", "sc": "python",
    "rb": "ruby", "rake": "ruby", "rbw": "ruby", "gemspec": "ruby", "builder": "ruby", "thor": "ruby",
    "jbuilder": "ruby", "podspec": "ruby", "rabl": "ruby",
    "rs": "rust",
    "tf": "terraform", "tfvars": "terraform",
    "ts": "typescript", "tsx": "typescript",
    "yml": "yaml", "yaml": "yaml",
    "zig": "zig",
}


def mode_for_extension(extension: str) -> Optional[str]:
    """The Howl mode of a file extension, or None when no mode has it."""
    return _EXTENSIONS.get(extension.lower())


# the file names that name the base mode of a template: Howl's erb, jinja2 and etlua modes match them on the file name
_BASE_PATTERNS: Dict[str, re.Pattern] = {
    "erb": re.compile(r"\.([A-Za-z0-9]+)\.erb"),
    "jinja2": re.compile(r"\.([A-Za-z0-9]+)\.j[2inja]*$"),
    "etlua": re.compile(r"\.([A-Za-z0-9]+)\.etlua"),
}


def base_for(mode: str, title: str) -> Optional[str]:
    """The base mode of a template of the mode, from the file name: html when the name names no mode, None for a mode that
    is not a template. An etlua file named for xml is html too, as Howl's etlua mode has it."""
    pattern = _BASE_PATTERNS.get(mode)
    if pattern is None:
        return None
    found = pattern.search(title)
    if found is None or (mode == "etlua" and found.group(1) == "xml"):
        return "html"
    return mode_for_extension(found.group(1)) or "html"
