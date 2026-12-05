"""Settings with two scopes that use the same keys: global (per user) and project.

Both scopes are EditorConfig files, so the whole program has one configuration format:

* global: ``$XDG_CONFIG_HOME/ogmkdev/.editorconfig`` (default ``~/.config/ogmkdev/.editorconfig``),
  its ``[*]`` section applies to every file;
* project: ``.editorconfig`` in the project root, applies to the files below it.

A file's effective settings are the global ones, overridden by the EditorConfig files of the file's
directories (the nearest wins, as in EditorConfig). Writing a value equal to the default removes the
key, so the value is inherited again.

The settings dialog edits a model of the OtherSettings library (ogmkdev.othersettings): one provider per
setting, with the type the setting has (a checkbox, a number, a choice, a text line, rows). The categories of the
dialog are the ``group`` paths of the schema: "Diagnostics / PHP" is a category inside "Diagnostics", and a
path may be as deep as needed.

How a setting is shown is its UI reference (``Setting.ui``, see ``ui_of``): a switch, buttons side by side, a drop-down, rows with
"Add row" and the like. A setting that names none gets the one that fits its kind and its choices. A ``Panel`` is a part of a
category that is no setting and holds no value (the explorer of the project folders, the preview of a TODO style): it has a UI
reference too, and it is shown above the settings of its category. The dialog (``ogmkdev/frame/settings_dialog.py``) knows the UI
references by name, and a new one is registered there; this module knows no GTK.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from . import editorconfig
from .languages import LANGUAGES
from .outcome import Failure, failed
from .todos import STYLED_KEYWORDS, mark_kind
from .othersettings import (BooleanCheckboxProvider, ColorPickerProvider, NumberInputProvider, PairsProvider,
                            Pairs, PreStoredSettings, SettingProvider, SettingsTyp, StringLineProvider,
                            StringListProvider)

PHP_VERSIONS = tuple(LANGUAGES["php"].dialects)
SEVERITIES = ("error", "warning", "hint", "off")
KEYWORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
COLOUR_PATTERN = re.compile(r"#[0-9A-Fa-f]{6}")
CATEGORY_SEPARATOR = "/"
ATTACHED_KEY = "ogmkdev_attached_folders"  # the folders attached to the project: in the project's .editorconfig


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    group: str                      # the category path, parts separated by "/": "Diagnostics / PHP"
    kind: str                       # choice | int | bool | text | color | pairs | folders | list | rules
    default: str                    # the text the file holds: a list of texts is "a,b", rules are "x=test; y=build"
    choices: Tuple[str, ...] = ()   # of a choice; of rules: the roles a rule can give
    section: str = "*"              # the EditorConfig section the value is written to
    scopes: Tuple[str, ...] = ("global", "project")  # the settings dialogs that edit the setting
    ui: str = ""                    # the UI reference: how the dialog shows it; empty: the one that fits the kind (ui_of)

    @property
    def category(self) -> Tuple[str, ...]:
        return tuple(part.strip() for part in self.group.split(CATEGORY_SEPARATOR) if part.strip())


@dataclass(frozen=True)
class Panel:
    """A part of a category that is no setting: it has no value, only a UI reference. It shows or edits settings: the explorer of
    the project folders edits the folder lists, the rules and the ignored names; the preview of a TODO style shows what its six
    settings (``members``) make. The dialog shows the panels of a category above the settings of that category."""

    key: str
    label: str
    group: str
    ui: str
    members: Tuple[str, ...] = ()   # the keys of the settings it shows or edits
    scopes: Tuple[str, ...] = ("global", "project")
    sample: str = ""                # the text a preview shows (the TODO keyword of a style)

    @property
    def category(self) -> Tuple[str, ...]:
        return tuple(part.strip() for part in self.group.split(CATEGORY_SEPARATOR) if part.strip())


# What a rule of the folder rules can give (the roles of the project explorer, and "none"); ``choice_label`` words them.
RULE_ROLES = ("source", "test", "build", "artifacts", "assets", "none")
# The words of choices that are no words as they are (what the buttons and the drop-downs of the dialog show).
CHOICE_LABELS = {"lf": "LF", "crlf": "CRLF", "cr": "CR", "utf-8": "UTF-8", "utf-8-bom": "UTF-8 BOM", "latin1": "Latin-1",
                 "space": "Spaces", "tab": "Tabs", "none": "No role"}
ON_OFF = ("on", "off")
SEGMENT_CHOICES, SEGMENT_WIDTH = 4, 10  # up to this many choices, none longer than this, are buttons side by side


def choice_label(choice: str) -> str:
    """The words a choice has in the dialog: ``crlf`` is CRLF, ``warning`` is Warning."""
    return CHOICE_LABELS.get(choice, choice[:1].upper() + choice[1:])


# The TODO styles: the standard one (of the keywords without a style of their own) and one for each keyword of
# todos.STYLED_KEYWORDS. A style has a text colour, a background colour and the flags bold, italic, underline and
# strikethrough, in this order.
TODO_STYLE_DEFAULTS: Dict[str, Tuple[str, str, bool, bool, bool, bool]] = {
    "": ("#1E1B26", "#F7D774", True, False, False, False),
    "FIXME": ("#FFFFFF", "#CF222E", True, False, False, False),
    "XXX": ("#1E1B26", "#FB8500", True, False, False, False),
    "HACK": ("#FFFFFF", "#8250DF", True, False, False, False),
    "TODO": ("#1E1B26", "#F7D774", True, False, False, False),
    "NOTE": ("#1E1B26", "#A5D6FF", False, True, False, False),
}


def todo_style_prefix(keyword: str) -> str:
    """The key of a TODO style setting starts with this: ogmkdev_todo_ for the standard style, ogmkdev_todo_fixme_ for
    FIXME."""
    return f"ogmkdev_todo_{keyword.lower()}_" if keyword else "ogmkdev_todo_"


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _todo_style_settings(keyword: str) -> Tuple[Setting, ...]:
    prefix = todo_style_prefix(keyword)
    group = f"Colors / TODO / {keyword or 'Other keywords'}"
    text, background, bold, italic, underline, strike = TODO_STYLE_DEFAULTS[keyword]
    return (
        Setting(prefix + "color_text", "Text colour", group, "color", text),
        Setting(prefix + "color_background", "Background colour", group, "color", background),
        Setting(prefix + "bold", "Bold", group, "bool", _flag(bold)),
        Setting(prefix + "italic", "Italic", group, "bool", _flag(italic)),
        Setting(prefix + "underline", "Underline", group, "bool", _flag(underline)),
        Setting(prefix + "strike_through", "Strikethrough", group, "bool", _flag(strike)),
    )


_TODO_STYLE_SETTINGS: Tuple[Setting, ...] = tuple(
    setting for keyword in ("",) + STYLED_KEYWORDS for setting in _todo_style_settings(keyword))

SCHEMA: Tuple[Setting, ...] = (
    Setting("indent_style", "Indent style", "Editor / Indentation", "choice", "space", ("space", "tab")),
    Setting("indent_size", "Indent size", "Editor / Indentation", "int", "4"),
    Setting("tab_width", "Tab width", "Editor / Indentation", "int", "4"),
    Setting("end_of_line", "Line endings", "Editor / Files", "choice", "lf", ("lf", "crlf", "cr")),
    Setting("charset", "Charset", "Editor / Files", "choice", "utf-8", ("utf-8", "utf-8-bom", "latin1")),
    Setting("trim_trailing_whitespace", "Trim trailing whitespace", "Editor / Files", "bool", "false"),
    Setting("insert_final_newline", "Final newline", "Editor / Files", "bool", "true"),
    Setting("ogmkdev_autosave", "Autosave while typing (--autosave starts it on)", "Editor / Behaviour", "choice",
            "off", ("on", "off")),
    Setting("ogmkdev_cursor_style", "Cursor shape (the extra carets of a multiple selection have it too; an editor "
            "without focus keeps it, dimmed)", "Editor / Cursor", "choice", "line", ("line", "block", "underline")),
    Setting("ogmkdev_cursor_blink", "Cursor blinks", "Editor / Cursor", "choice", "on", ("on", "off")),
    Setting("ogmkdev_appearance", "Light or dark colours (the --mode option of the start overrides it)",
            "Colors / Appearance", "choice", "light", ("light", "dark")),
    Setting("ogmkdev_syntax_highlight", "Syntax highlighting", "Colors / Syntax", "choice", "on", ("on", "off")),
    Setting("ogmkdev_current_line", "Highlight the current line", "Colors / Syntax", "bool", "true"),
    Setting("ogmkdev_change_marks", "Change marks in the gutter (since the last save)", "Colors / Changes", "choice",
            "on", ("on", "off")),
    Setting("ogmkdev_change_color_added", "Colour of added lines", "Colors / Changes", "color", "#3FB950"),
    Setting("ogmkdev_change_color_modified", "Colour of modified lines", "Colors / Changes", "color", "#58A6FF"),
    Setting("ogmkdev_change_color_deleted", "Colour of deleted lines", "Colors / Changes", "color", "#F85149"),
    *_TODO_STYLE_SETTINGS,
    Setting("ogmkdev_dialect", "PHP version", "Languages / PHP", "choice", "8.6", PHP_VERSIONS, section="*.php"),
    Setting("ogmkdev_markup_inspection", "XML and HTML inspection: structure, selectors, id and file references "
            "(never in PHP files)", "Languages / Markup", "choice", "on", ("on", "off")),
    Setting("ogmkdev_source_roots", "Source folders (none listed: src, source, app, lib and include are source folders)",
            "File Tree / Folders", "list", ""),
    Setting("ogmkdev_test_roots", "Test folders", "File Tree / Folders", "list", "tests,test,spec"),
    Setting("ogmkdev_build_roots", "Build folders (coloured as build)", "File Tree / Folders", "list",
            "build,dist,out,target,bin,obj"),
    Setting("ogmkdev_artifact_roots", "Artifact folders (coloured as artifacts)", "File Tree / Folders", "list",
            "artifacts,coverage,reports,logs"),
    Setting("ogmkdev_asset_roots", "Asset folders (coloured as assets)", "File Tree / Folders", "list",
            "assets,static,public,resources,images,fonts"),
    Setting("ogmkdev_folder_rules", "Folder rules: the first row that fits a folder gives it its role (a name may use * and "
            "?, like *_api or ui_*; a rule counts for everything below the folder too)",
            "File Tree / Rules", "rules", "", RULE_ROLES),
    Setting(ATTACHED_KEY, "Attached folders, relative to the project (File > Add Folder adds one)",
            "File Tree / Folders", "folders", "", scopes=("project",)),
    Setting("ogmkdev_exclude", "Ignored folders and files (not in the tree, not indexed, not searched; a name may use * "
            "and ?)", "File Tree / Ignored", "list", ".git,node_modules,__pycache__,vendor,.idea,*.iml"),
    Setting("ogmkdev_git_colors", "Git status colours in the tree and the Git panel", "File Tree / Git", "choice", "on",
            ("on", "off")),
    Setting("ogmkdev_diagnostics", "Error hinting", "Diagnostics / Problems", "choice", "on", ("on", "off")),
    Setting("ogmkdev_diagnostic_marks", "Underline problems in the editor (message as tooltip)",
            "Diagnostics / Problems", "choice", "on", ("on", "off")),
    Setting("ogmkdev_diagnostic_php_function", "PHP library functions newer than the version", "Diagnostics / PHP",
            "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_php_partial_application", "PHP 8.6 placeholders on older versions",
            "Diagnostics / PHP", "choice", "error", SEVERITIES),
    Setting("ogmkdev_diagnostic_heredoc_unterminated", "Unterminated heredoc", "Diagnostics / Code",
            "choice", "error", SEVERITIES),
    Setting("ogmkdev_diagnostic_js_syntax", "ECMAScript syntax errors", "Diagnostics / Code", "choice", "error",
            SEVERITIES),
    Setting("ogmkdev_diagnostic_baredown_fence", "Unclosed BareDown code block", "Diagnostics / Code",
            "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_sql_not_supported", "ENGINE on a dialect without it", "Diagnostics / Code",
            "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_json_syntax", "JSON syntax errors", "Diagnostics / Data and markup", "choice",
            "error", SEVERITIES),
    Setting("ogmkdev_diagnostic_xml_syntax", "XML and SVG well-formedness", "Diagnostics / Data and markup",
            "choice", "error", SEVERITIES),
    Setting("ogmkdev_diagnostic_duplicate_id", "Duplicate id values in XML, SVG and HTML",
            "Diagnostics / Data and markup", "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_css_braces", "Unbalanced braces in CSS, SCSS and LESS",
            "Diagnostics / Data and markup", "choice", "error", SEVERITIES),
    Setting("ogmkdev_diagnostic_trailing_whitespace", "Trailing spaces and tabs (trim_trailing_whitespace)",
            "Diagnostics / Style", "choice", "hint", SEVERITIES),
    Setting("ogmkdev_diagnostic_indent_style", "Indentation against indent_style, or tabs mixed with spaces",
            "Diagnostics / Style", "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_line_length", "Lines longer than max_line_length", "Diagnostics / Style",
            "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_line_endings", "Line endings against end_of_line, or mixed endings",
            "Diagnostics / Style", "choice", "warning", SEVERITIES),
    Setting("ogmkdev_diagnostic_final_newline", "No newline at the end of the file (insert_final_newline)",
            "Diagnostics / Style", "choice", "hint", SEVERITIES),
    Setting("ogmkdev_todo_keywords", "TODO keywords in comments, each with a priority (1 is the most urgent)", "TODO",
            "pairs", "FIXME:1,XXX:2,HACK:2,TODO:3,NOTE:5"),
)
SETTINGS_BY_KEY: Dict[str, Setting] = {s.key: s for s in SCHEMA}

_STYLE_MEMBERS = ("color_text", "color_background", "bold", "italic", "underline", "strike_through")
# The panels, in the order they are shown above the settings of their category. A panel stands before the first setting of its
# own group, or of a group below it: the explorer of the project folders is the top of File Tree.
PANELS: Tuple[Panel, ...] = (
    Panel("ogmkdev_file_tree", "The folders of the project: choose a folder, then what it is", "File Tree", "explorer",
          members=("ogmkdev_source_roots", "ogmkdev_test_roots", "ogmkdev_build_roots", "ogmkdev_artifact_roots",
                   "ogmkdev_asset_roots", "ogmkdev_folder_rules", "ogmkdev_exclude", ATTACHED_KEY),
          scopes=("project",)),
    *(Panel(todo_style_prefix(keyword) + "preview", "How it looks", f"Colors / TODO / {keyword or 'Other keywords'}",
            "textstyle", members=tuple(todo_style_prefix(keyword) + name for name in _STYLE_MEMBERS),
            sample=keyword or "BUG")
      for keyword in ("",) + STYLED_KEYWORDS),
)
PANELS_BY_KEY: Dict[str, Panel] = {p.key: p for p in PANELS}


# The SettingsTyp each kind of setting has in the model (what its provider is).
TYP_OF_KIND = {"bool": SettingsTyp.CHECKBOX, "int": SettingsTyp.INPUT_NUMBER, "color": SettingsTyp.COLOR,
               "pairs": SettingsTyp.PAIRS, "choice": SettingsTyp.SELECT, "list": SettingsTyp.LIST,
               "rules": SettingsTyp.LIST, "text": SettingsTyp.TEXT_LINE, "folders": SettingsTyp.TEXT_LINE}
# The UI reference of a SettingsTyp: how the dialog shows a setting of that type when the setting names no other.
UI_OF_TYP = {SettingsTyp.CHECKBOX: "switch", SettingsTyp.INPUT_NUMBER: "spin", SettingsTyp.COLOR: "colour",
             SettingsTyp.PAIRS: "pairs", SettingsTyp.LIST: "rows", SettingsTyp.TEXT_LINE: "entry",
             SettingsTyp.SELECT: "dropdown"}


def typ_of(setting: Setting) -> SettingsTyp:
    """The SettingsTyp of a setting: what its provider in the model is, and so what values it takes and how it is shown."""
    return TYP_OF_KIND.get(setting.kind, SettingsTyp.TEXT_LINE)


def ui_of(setting: Setting) -> str:
    """The UI reference of a setting: the one it names, or the one its SettingsTyp has. A choice that is on or off is a switch,
    a few short choices are buttons side by side, the rest a drop-down; the rules are rows of a name and a role, and the attached
    folders rows of a folder (both are a list or a text as the model has it, shown their own way)."""
    if setting.ui:
        return setting.ui
    typ = typ_of(setting)
    if typ is SettingsTyp.SELECT:
        if tuple(setting.choices) == ON_OFF:
            return "switch"
        short = all(len(choice_label(choice)) <= SEGMENT_WIDTH for choice in setting.choices)
        return "segmented" if 2 <= len(setting.choices) <= SEGMENT_CHOICES and short else "dropdown"
    if setting.kind in ("rules", "folders"):
        return setting.kind
    return UI_OF_TYP.get(typ, "entry")


def default_global_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "ogmkdev", ".editorconfig")


class SettingsStore:
    def __init__(self, project_dir: str, global_path: Optional[str] = None) -> None:
        self.project_dir = os.path.abspath(project_dir)
        self.global_path = global_path or default_global_path()

    def path_for(self, scope: str) -> str:
        if scope == "global":
            return self.global_path
        if scope == "project":
            return os.path.join(self.project_dir, ".editorconfig")
        raise ValueError(f"unknown scope {scope!r}")

    def properties(self, scope: str) -> Dict[str, str]:
        """Every property written in one scope (all sections), also those of extensions, keyed by name."""
        path = self.path_for(scope)
        if not os.path.isfile(path):
            return {}
        values: Dict[str, str] = {}
        with open(path, encoding="utf-8") as handle:
            config = editorconfig.parse(handle.read(), path)
        for section in config.sections:
            values.update(section.properties)
        return values

    def read(self, scope: str) -> Dict[str, str]:
        """Values written in one scope (all sections), keyed by setting key: the settings of the schema only."""
        return {key: value for key, value in self.properties(scope).items() if key in SETTINGS_BY_KEY}

    def write(self, scope: str, setting: Setting, value: str) -> None:
        """Store ``value`` in the scope; the default value removes the key so it is inherited. A list of folders keeps its
        key even when it is empty: an empty list is a choice, which the projects file must not overrule."""
        stored = value if setting.kind == "folders" or value != setting.default else None
        editorconfig.write_property(self.path_for(scope), setting.section, setting.key, stored)

    def apply(self, scope: str, values: Dict[str, str]) -> None:
        for key, value in values.items():
            self.write(scope, SETTINGS_BY_KEY[key], value)

    def global_properties(self) -> Dict[str, str]:
        if not os.path.isfile(self.global_path):
            return {}
        with open(self.global_path, encoding="utf-8") as handle:
            config = editorconfig.parse(handle.read(), self.global_path)
        props: Dict[str, str] = {}
        for section in config.sections:
            if section.glob == "*":
                props.update(section.properties)
        return props

    def effective_for(self, file_path: str) -> Dict[str, str]:
        """The settings of a file: the global ones, then the project's file, then the file's own EditorConfig files. The
        project's file applies to the folders attached to the project too, as if they lay below it."""
        props = self.global_properties()
        props.update(editorconfig.effective_properties(file_path, base=self.path_for("project")))
        return props

    def value(self, key: str, file_path: Optional[str] = None) -> str:
        props = self.effective_for(file_path) if file_path else self.global_properties()
        return props.get(key, SETTINGS_BY_KEY[key].default)


def appearance_mode(store: SettingsStore) -> str:
    """The light or dark colours of the global setting; the default when the file holds another text."""
    setting = SETTINGS_BY_KEY["ogmkdev_appearance"]
    value = store.value(setting.key)
    return value if value in setting.choices else setting.default


def groups(schema: Sequence[Setting] = SCHEMA):
    """Settings grouped by their group path, in schema order."""
    result: Dict[str, list] = {}
    for setting in schema:
        result.setdefault(setting.group, []).append(setting)
    return list(result.items())


def in_category(setting: Union[Setting, Panel], path: str) -> bool:
    """Whether the setting (or the panel) lies in the category ``path`` ("Diagnostics", or "Diagnostics / PHP") or below it."""
    wanted = tuple(part.strip() for part in path.split(CATEGORY_SEPARATOR) if part.strip())
    return setting.category[:len(wanted)] == wanted


def panels_in(path: str, scope: str, panels: Sequence[Panel] = PANELS) -> List[Panel]:
    """The panels the page of the category ``path`` shows in the dialog of the scope, in their order."""
    return [panel for panel in panels if in_category(panel, path) and scope in panel.scopes]


def page_order(shown: Sequence[Setting], panels: Sequence[Panel]) -> List[Union[Setting, Panel]]:
    """What a page shows, top to bottom: the settings in their order, and each panel before the first setting of its own group
    or of a group below it (above all of them when no setting is of its group)."""
    items: List[Union[Setting, Panel]] = list(shown)
    above = 0  # the panels without a setting of their group stand above everything, in their order
    for panel in panels:
        spot = next((index for index, setting in enumerate(items)
                     if isinstance(setting, Setting) and in_category(setting, panel.group)), None)
        if spot is None:
            items.insert(above, panel)
            above += 1
        else:
            items.insert(spot, panel)
    return items


def category_tree(schema: Sequence[Setting] = SCHEMA) -> List[Dict[str, Any]]:
    """The categories as a tree of nodes: each node has its name, its path, its child nodes and the settings that
    sit directly in it. The depth is not limited."""
    root: Dict[str, Any] = {"children": {}, "settings": []}
    for setting in schema:
        node = root
        path: List[str] = []
        for part in setting.category:
            path.append(part)
            node = node["children"].setdefault(part, {"name": part, "path": " / ".join(path), "children": {},
                                                      "settings": []})
        node["settings"].append(setting)

    def convert(children: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [{"name": node["name"], "path": node["path"], "settings": node["settings"],
                 "children": convert(node["children"])} for node in children.values()]

    return convert(root["children"])


def search(query: str, schema: Sequence[Setting] = SCHEMA) -> List[Setting]:
    """The settings whose label, key, category and choices contain every word of the query (ignoring case).
    An empty query finds every setting."""
    words = query.lower().split()
    if not words:
        return list(schema)
    found = []
    for setting in schema:
        text = " ".join([setting.label, setting.key, setting.group, " ".join(setting.choices)]).lower()
        if all(word in text for word in words):
            found.append(setting)
    return found


Value = Union[bool, int, str, Pairs, List[str]]
ROW_KINDS = ("list", "rules")  # the kinds whose value is a list of texts: the model holds them as rows


def default_value(setting: Setting) -> Value:
    """The default of a setting as its typed value."""
    if setting.kind == "bool":
        return setting.default.strip().lower() == "true"
    if setting.kind == "int":
        return int(setting.default)
    if setting.kind == "pairs":
        parsed = parse_pairs(setting.key, setting.default)
        return parsed if not isinstance(parsed, Failure) else []
    if setting.kind in ROW_KINDS:
        return rows_of(setting, setting.default)
    return setting.default


def rows_of(setting: Setting, text: str) -> List[str]:
    """The rows a text has for a setting that is shown as rows, blank ones dropped: "tests, test" is two rows, the rules
    "web=assets; tests=none" are two (they are separated by ';', everything else by ','), and "FIXME:1,TODO:3" are two rows of
    the pairs. A row that holds the separator itself cannot be written in this form."""
    separator = ";" if setting.kind == "rules" else ","
    return [item.strip() for item in text.split(separator) if item.strip()]


def text_of_rows(setting: Setting, rows: Sequence[str]) -> str:
    """The rows as the EditorConfig file keeps them (the inverse of ``rows_of``): blank rows are dropped, and a row is
    stripped. Rules are joined with "; ", the attached folders with ", ", the rest with ","."""
    items = [row.strip() for row in rows if row.strip()]
    if setting.kind == "rules":
        return "; ".join(items)
    return (", " if setting.kind == "folders" else ",").join(items)


def parse_pairs(key: str, text: str) -> Union[Pairs, Failure]:
    """The keyword and priority pairs of a text such as "FIXME:1,TODO:3", or the reason it is not one. An empty text
    holds no pairs."""
    pairs: Pairs = []
    for item in text.split(","):
        entry = item.strip()
        if not entry:
            continue
        keyword, separator, priority = entry.partition(":")
        keyword = keyword.strip()
        priority = priority.strip()
        if separator != ":" or KEYWORD_PATTERN.fullmatch(keyword) is None or not priority.isdigit():
            return failed(f"{key}: expected KEYWORD:PRIORITY pairs such as TODO:3, got {entry!r}")
        pairs.append((keyword, int(priority)))
    return pairs


def pairs_text(pairs: Pairs) -> str:
    """The pairs as the EditorConfig file keeps them: "FIXME:1,TODO:3"."""
    return ",".join(f"{keyword}:{priority}" for keyword, priority in pairs)


def folder_list(text: str) -> List[str]:
    """The folders of a text such as "../lib, /opt/shared": comma separated, empty items dropped. A folder whose name holds
    a comma cannot be written in this form."""
    return [item.strip() for item in text.split(",") if item.strip()]


def folders_text(folders: Sequence[str]) -> str:
    """The folders as the EditorConfig file keeps them (the inverse of folder_list)."""
    return ", ".join(folders)


def in_scope(setting: Setting, scope: str) -> bool:
    """Whether the settings dialog of the scope edits the setting."""
    return scope in setting.scopes


def parse_value(setting: Setting, text: str) -> Union[Value, Failure]:
    """The typed value of a text for the setting, or the reason it is not one. Nothing is raised for a bad text."""
    if setting.kind == "bool":
        lowered = text.strip().lower()
        if lowered in ("true", "false"):
            return lowered == "true"
        return failed(f"{setting.key}: expected true or false, got {text!r}")
    if setting.kind == "int":
        try:
            return int(text)
        except ValueError:
            return failed(f"{setting.key}: expected a whole number, got {text!r}")
    if setting.kind == "color":
        colour = text.strip().upper()
        if COLOUR_PATTERN.fullmatch(colour) is not None:
            return colour
        return failed(f"{setting.key}: expected a colour such as #3FB950, got {text!r}")
    if setting.kind == "pairs":
        return parse_pairs(setting.key, text)
    if setting.kind in ROW_KINDS:
        return rows_of(setting, text)
    return text


def typed_value(setting: Setting, text: str) -> Value:
    """The typed value of a text; the default when the text is not a valid value (the lenient reading of a file)."""
    parsed = parse_value(setting, text)
    if isinstance(parsed, Failure):
        return default_value(setting)
    return parsed


def text_value(setting: Setting, value: Value) -> str:
    """The text the EditorConfig file keeps for a value of the setting (the inverse of parse_value)."""
    if setting.kind == "bool" and isinstance(value, bool):
        return "true" if value else "false"
    if setting.kind == "int" and isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if setting.kind == "pairs" and isinstance(value, list):
        return pairs_text(value)
    if setting.kind in ROW_KINDS and isinstance(value, list) and all(isinstance(row, str) for row in value):
        return text_of_rows(setting, value)
    if isinstance(value, str):
        return value
    return setting.default  # a value of another type than its setting: the default stands in for it


def provider_for(setting: Setting, text: str) -> SettingProvider:
    """The OtherSettings provider of a setting, holding the value the text has."""
    value = typed_value(setting, text)
    if setting.kind == "bool" and isinstance(value, bool):
        return BooleanCheckboxProvider(value)
    if setting.kind == "int" and isinstance(value, int) and not isinstance(value, bool):
        return NumberInputProvider(value)
    if setting.kind == "color" and isinstance(value, str):
        return ColorPickerProvider(value)
    if setting.kind == "pairs" and isinstance(value, list):
        return PairsProvider(value)
    if setting.kind in ROW_KINDS and isinstance(value, list):
        return StringListProvider([str(row) for row in value])
    if setting.kind == "choice" and isinstance(value, str):
        return SettingProvider(value, SettingsTyp.SELECT)
    if isinstance(value, str):
        return StringLineProvider(value)
    return StringLineProvider(setting.default)


def build_model(values: Dict[str, str], schema: Sequence[Setting] = SCHEMA) -> PreStoredSettings:
    """The settings dialog's model: a provider for every setting, holding the value in ``values`` or the default."""
    return PreStoredSettings({setting.key: provider_for(setting, values.get(setting.key, setting.default))
                              for setting in schema})


def set_model_text(model: PreStoredSettings, setting: Setting, text: str) -> Union[Value, Failure]:
    """Puts a text into the model under the setting's type. A text that is not a valid value leaves the model as it
    is, and the reason is returned."""
    parsed = parse_value(setting, text)
    if isinstance(parsed, Failure):
        return parsed
    if setting.kind == "bool" and isinstance(parsed, bool):
        model.set_boolean(setting.key, parsed)
        return parsed
    if setting.kind == "int" and isinstance(parsed, int) and not isinstance(parsed, bool):
        model.set_number(setting.key, parsed)
        return parsed
    if setting.kind == "color" and isinstance(parsed, str):
        stored = model.set_color(setting.key, parsed)
        return stored if isinstance(stored, Failure) else parsed
    if setting.kind == "pairs" and isinstance(parsed, list):
        stored_pairs = model.set_pairs(setting.key, parsed)
        return stored_pairs if isinstance(stored_pairs, Failure) else parsed
    if setting.kind in ROW_KINDS and isinstance(parsed, list):
        stored_rows = model.set_list(setting.key, [str(row) for row in parsed])
        return stored_rows if isinstance(stored_rows, Failure) else parsed
    if setting.kind in ("choice", "text", "folders") and isinstance(parsed, str):
        model.set_string(setting.key, parsed)
        return parsed
    return failed(f"{setting.key}: the value does not fit the setting")


def model_text(model: PreStoredSettings, setting: Setting) -> str:
    """The text of a setting as the model holds it; the default text when the model holds no value for it."""
    value = model.get(setting.key)
    if isinstance(value, Failure):
        return setting.default
    return text_value(setting, value)


def model_values(model: PreStoredSettings, schema: Sequence[Setting] = SCHEMA) -> Dict[str, str]:
    """The text of every setting of the model, keyed by setting key (what the store writes)."""
    return {setting.key: model_text(model, setting) for setting in schema}


def todo_style_rows(value: Callable[[str], str]) -> List[Tuple[str, str, str, bool, bool, bool, bool]]:
    """The TODO styles for Howl, one row for each kind (todos.mark_kind): (kind, text colour, background colour, bold,
    italic, underline, strikethrough), the values typed as their settings type them. ``value`` gives the text of a
    setting key, as the project's settings hold it."""
    rows = []
    for keyword in ("",) + STYLED_KEYWORDS:
        prefix = todo_style_prefix(keyword)
        typed = {name: typed_value(SETTINGS_BY_KEY[prefix + name], value(prefix + name))
                 for name in ("color_text", "color_background", "bold", "italic", "underline", "strike_through")}
        rows.append((mark_kind(keyword), typed["color_text"], typed["color_background"], typed["bold"],
                     typed["italic"], typed["underline"], typed["strike_through"]))
    return rows
