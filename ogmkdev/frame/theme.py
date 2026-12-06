"""Colours of the frame and of Howl's editor, both from the palettes in ogmkdev/theme.py.

The frame gets GTK 4 CSS for its own chrome; Howl gets a Howl theme file (CSS with the editor's
style names) that is registered and selected in the editor (see HOWL_EMBED_THEME in application.moon).
"""

from __future__ import annotations

import os
from typing import Dict, Tuple

from .. import theme as palettes

# Howl style names and the palette entries they take (style name, palette key)
HOWL_STYLES = (
    ("default", "foreground"), ("comment", "comment"), ("keyword", "keyword"), ("string", "string"),
    ("number", "number"), ("operator", "operator"), ("regex", "regexp"), ("variable", "variable"),
    ("key", "attribute"), ("function", "heading"), ("type", "engine"), ("member", "attribute"),
    # BareDown (howl/bundles/baredown): the block markers and the inline spans
    ("heading", "heading"), ("marker", "marker"), ("bullet", "bullet"), ("ordered", "ordered"),
    ("quote", "quote"), ("rule", "rule"), ("fence", "fence"), ("code", "code"), ("link", "link"),
    ("bold", "foreground"), ("italic", "foreground"),
)
# The text properties of a style, in Howl's theme keys (font-weight, font-style, text-decoration)
HOWL_STYLE_FONTS = {
    "heading": "font-weight: bold;", "marker": "font-weight: bold;", "bold": "font-weight: bold;",
    "italic": "font-style: italic;", "quote": "font-style: italic;", "link": "text-decoration: underline;",
}


def _mix(first: str, second: str, weight: float) -> str:
    """The colour ``weight`` of the way from ``first`` to ``second`` (both #RRGGBB)."""
    one = [int(first[i:i + 2], 16) for i in (1, 3, 5)]
    two = [int(second[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a + (b - a) * weight):02X}" for a, b in zip(one, two))


def caret_colours(colors: Dict[str, str]) -> Dict[str, str]:
    """The colours of the cursor: ``active`` is the text colour, ``inactive`` (an editor without focus) is the same colour
    dimmed towards the background, so the cursor keeps its shape and is still seen."""
    return {"active": colors["foreground"], "inactive": _mix(colors["foreground"], colors["background"], 0.4),
            "text": colors["background"]}


def cursor_flairs(colors: Dict[str, str]) -> list:
    """The flair rules of the cursor and the extra carets, in the three shapes of ogmkdev_cursor_style, active and not: the
    line, the block (the letter under it in the colour of the background) and the underline; without focus the line and the
    underline are dimmed, the block is its outline."""
    caret = caret_colours(colors)
    return [
        f"flair.cursor {{ shape: pipe; border-color: {caret['active']}; width: 2; height: text; minimum-width: 2; }}",
        f"flair.block_cursor {{ shape: rectangle; background-color: {caret['active']}; color: {caret['text']}; "
        f"height: text; minimum-width: letter; }}",
        f"flair.underline_cursor {{ shape: underline; border-color: {caret['active']}; width: 2; height: text; "
        f"minimum-width: letter; }}",
        f"flair.inactive_cursor {{ shape: pipe; border-color: {caret['inactive']}; width: 2; height: text; "
        f"minimum-width: 2; }}",
        f"flair.inactive_block_cursor {{ shape: rectangle; border-color: {caret['inactive']}; width: 1; height: text; "
        f"minimum-width: letter; }}",
        f"flair.inactive_underline_cursor {{ shape: underline; border-color: {caret['inactive']}; width: 1; "
        f"height: text; minimum-width: letter; }}",
    ]


# How much of the accent colour the text that a flair marks is veiled with: the row that is selected in a list of the editor
# (the completion, the code templates) and a hit of a search
VEIL_ALPHA = 0.22


def veil_flair(name: str, colors: Dict[str, str]) -> str:
    """The flair rule ``name``: a veil of the accent colour. A flair is drawn over the text, not under it, so the veil is
    translucent; an opaque one would hide the text it marks."""
    return f"flair.{name} {{ shape: rectangle; background-color: alpha({colors['accent']}, {VEIL_ALPHA}); }}"


def tone_colours(mode: str, colors: Dict[str, str]) -> Dict[str, str]:
    """The colours the icons of the toolbar take by their role, from the palette (they are the colours of the folder roles in the
    tree, so run is the green of the tests and the debugger steps are the blue of the sources): ``run``, ``stop`` (also the
    breakpoint), ``debug``, ``attention`` and ``accent``. An icon without a tone has the colour of the text."""
    return {"run": role_colour(mode, "test"), "stop": colors["breakpoint"], "debug": role_colour(mode, "source"),
            "attention": role_colour(mode, "build"), "accent": colors["accent"]}


def tone_css(mode: str, colors: Dict[str, str]) -> list:
    """The rules that colour a button of the toolbar by its tone (the class ``tone-<name>``). A symbolic icon is painted in the
    ``color`` of its button, so this is all it takes; the text and the hover of a flat button keep the colours of the chrome."""
    return [f".ogmkdev-frame .ogmkdev-toolbar button.tone-{name} {{ color: {colour}; }}"
            for name, colour in tone_colours(mode, colors).items()]


def ui_font_rule(family: str = "", points: float = 0.0) -> str:
    """The rule that gives a toast the font of the desktop, the one of the menus and the trees. A toast is a popover that hangs on
    the text of the editor, and a popover inherits the font of what it hangs on: the monospace font of the editor, which the card
    must not keep (the places that are code, the signature of a declaration and the text of a template, say so themselves).
    Without the font of the desktop it goes back to the default of GTK."""
    if not family:
        return ".ogmkdev-toast { font-family: initial; font-size: initial; }"
    size = f" font-size: {points:g}pt;" if points > 0 else ""
    return f'.ogmkdev-toast {{ font-family: "{family}";{size} }}'


def frame_css(mode: str, scheme: str, ui_font: Tuple[str, float] = ("", 0.0)) -> str:
    """The CSS of the frame: the palette's rules and those of the chrome of the frame. ``ui_font`` is the family and the size in
    points of the font of the desktop (``window.desktop_font``)."""
    colors = palettes.palette(mode, scheme)
    return palettes.css(colors) + "\n" + "\n".join([
        ui_font_rule(*ui_font),
        f".ogmkdev-frame .ogmkdev-statusbar {{ background-color: {colors['chrome']}; "
        f"color: {colors['chrome_text']}; padding: 3px 8px; border-top: 1px solid {colors['chrome_border']}; }}",
        f".ogmkdev-frame .ogmkdev-toolbar {{ background-color: {colors['chrome']}; padding: 2px 4px; "
        f"border-bottom: 1px solid {colors['chrome_border']}; }}",
        *tone_css(mode, colors),
        *role_css(mode),
        f".ogmkdev-frame .ogmkdev-statusbar label {{ color: {colors['chrome_text']}; }}",
        # the strip a tab is dropped on while it is dragged (a side that is empty or closed), and under the pointer
        f".ogmkdev-dropzone {{ background-color: alpha({colors['accent']}, 0.16); "
        f"border: 2px dashed {colors['accent']}; margin: 4px; }}",
        f".ogmkdev-dropzone.over {{ background-color: alpha({colors['accent']}, 0.38); "
        f"border-style: solid; }}",
        f".ogmkdev-dropzone label {{ background-color: transparent; color: {colors['accent']}; "
        f"font-weight: bold; }}",
        "",
    ])


def howl_css(mode: str, scheme: str) -> str:
    colors = palettes.palette(mode, scheme)
    variables = "\n".join(f"  --{key.replace('_', '-')}: {value};" for key, value in colors.items())
    rules = [
        ":root {", variables, "}",
        # (no rule on 'window': Howl's theme is loaded with a priority above the frame's, so a colour of the editor on every window
        # would cover the chrome of the frame and its dialogs wherever they leave a margin)
        f".content-box {{ background-color: {colors['background']}; }}",
        f".gutter {{ background-color: {colors['gutter_background']}; color: {colors['gutter_foreground']}; }}",
        f".indicator {{ background-color: {colors['chrome']}; color: {colors['chrome_text']}; }}",
        f"flair.current_line {{  shape: rectangle; background-color: {colors['current_line']}; }}",
        # thin scrollbar in the text colour, no bright track
        # same selectors as Howl's own themes, so they win over the default scrollbar
        f"scrollbar range trough {{ background-color: transparent; }}",
        f"scrollbar range trough slider {{ min-width: 6px; min-height: 6px; border-radius: 3px; "
        f"background-color: alpha({colors['foreground']}, 0.22); }}",
        f"scrollbar range {{ background-color: transparent; }}",
        veil_flair("search", colors),
        # the edge line (eclipse-style margin) at the column of the file's max_line_length
        f"flair.edge_line {{ shape: pipe; border-color: {colors['gutter_foreground']}; width: 1px; }}",
        veil_flair("list-selection", colors),
        # what the mouse can follow (a name of the index, a file that the text names) is underlined while the mouse is on it
        f"flair.pointer-link {{ shape: underline; border-color: {colors['link']}; width: 1px; }}",
        *cursor_flairs(colors),
        # the editor is the editing surface only: no title bar, no processes, activity or inspection
        # indicators; the cursor position (footer) stays
        # GTK 4 CSS has no display property: the extra indicators are made empty and transparent
        ".indicator.processes, .indicator.activity, .indicator.inspections {"
        " min-width: 0; min-height: 0; margin: 0; padding: 0; opacity: 0; }",
    ]
    for style, key in HOWL_STYLES:
        fonts = f" {HOWL_STYLE_FONTS[style]}" if style in HOWL_STYLE_FONTS else ""
        rules.append(f"style.{style} {{ color: {colors[key]};{fonts} }}")
    return "\n".join(rules) + "\n"


def write_howl_theme(mode: str, scheme: str, folder: str) -> str:
    """Writes the Howl theme file for mode and scheme into ``folder`` and returns its path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"ogmkdev-{mode}-{scheme}.css")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(howl_css(mode, scheme))
    return path


def theme_name(mode: str, scheme: str) -> str:
    return f"oGMKDev {mode.capitalize()} {scheme.capitalize()}"


def palette_for(mode: str, scheme: str) -> Dict[str, str]:
    return palettes.palette(mode, scheme)


# Colours of the folder roles in the tree (ogmkdev/workspace.py): test, source, build, artifacts, assets
ROLE_COLOURS = {
    "light": {"source": "#0969da", "test": "#1a7f37", "build": "#9a6700", "artifacts": "#8250df",
              "assets": "#bf3989"},
    "dark": {"source": "#58a6ff", "test": "#3fb950", "build": "#d29922", "artifacts": "#a371f7",
             "assets": "#f778ba"},
}


def role_colour(mode, role):
    """The colour of a folder role in light or dark mode, None when the role has none."""
    return ROLE_COLOURS.get(mode, ROLE_COLOURS["light"]).get(role)


# What is not shown (an ignored or hidden folder, a dot-folder) is dimmed to this: not one of the roles.
MUTED_COLOURS = {"light": "#8c959f", "dark": "#6e7681"}


def muted_colour(mode):
    """The colour of what the tree does not show, in the explorer of the project settings."""
    return MUTED_COLOURS.get(mode, MUTED_COLOURS["light"])


def role_css(mode: str) -> list:
    """The rules that colour the buttons of the explorer of the project settings by the role they choose (the class ``role-<choice>``):
    the text has the colour the role has in the tree, and the button that is down a tint of it. Automatic and No role keep the colours of
    the chrome."""
    colours = dict(ROLE_COLOURS.get(mode, ROLE_COLOURS["light"]))
    colours["hidden"] = colours["ignored"] = muted_colour(mode)  # neither is shown: both are dimmed, and their buttons say which
    rules = []
    for name, colour in colours.items():
        button = f".ogmkdev-roles button.role-{name}"
        # the label of a button has its own colour rule (ogmkdev/theme.py), so it is named as well as the button
        rules.append(f"{button}, {button} label {{ color: {colour}; }}")
        rules.append(f"{button}:checked {{ background-color: alpha({colour}, 0.20); }}")
    return rules
