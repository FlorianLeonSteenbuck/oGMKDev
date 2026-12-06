"""Colors for the editor: light and dark modes and three color schemes.

* ``blend`` (default) keeps the dark-grey structure of common IDE defaults and adds Eclipse's purple
  for keywords, markers and accents. Backgrounds carry a slight violet tint.
* ``classic`` and ``eclipse`` replace the syntax colors with those of two common IDE palettes.

The palettes are plain data. :func:`tag_properties` turns a palette into text-tag properties,
:func:`css` into widget colors, and :func:`contrast_ratio` lets the tests check readability.
"""

from __future__ import annotations

from typing import Dict, List

from . import langcolors

MODES = ("light", "dark")
SCHEMES = ("blend", "classic", "eclipse")

BASE: Dict[str, Dict[str, str]] = {
    "light": {
        "background": "#FFFFFF", "foreground": "#1E1B26",
        "chrome": "#F4F3F6", "chrome_text": "#1E1B26", "chrome_border": "#D6D2DE",
        "gutter_background": "#F7F5FA", "gutter_foreground": "#8E86A0",
        "current_line": "#E8F2FE", "selection": "#DCCBF2", "accent": "#7A2EC0",
        "error_background": "#FBD5DA",
        "keyword": "#7A2EC0", "string": "#067D17", "comment": "#6B7280", "number": "#1750EB",
        "regexp": "#B3267A", "operator": "#1E1B26", "engine": "#0E6F86", "heading": "#1750EB",
        "marker": "#7A2EC0", "bullet": "#7A2EC0", "ordered": "#7A2EC0", "quote": "#5B6470",
        "rule": "#6B7280", "fence": "#6B7280", "code": "#0F766E", "code_background": "#F3F1F8",
        "code_inline": "#0F766E", "link": "#1750EB",
        "breakpoint": "#E53935", "execution": "#FFE27A",
        "variable": "#9A4A00", "attribute": "#5E6B00",
    },
    "dark": {
        "background": "#2B2B2D", "foreground": "#BCBEC4",
        "chrome": "#3C3F41", "chrome_text": "#BCBEC4", "chrome_border": "#515457",
        "gutter_background": "#313335", "gutter_foreground": "#6F737A",
        "current_line": "#2F3340", "selection": "#3D3152", "accent": "#B983E0",
        "error_background": "#4A2226",
        "keyword": "#B983E0", "string": "#6AAB73", "comment": "#9499A2", "number": "#6897BB",
        "regexp": "#E07A8F", "operator": "#BCBEC4", "engine": "#4FC1C9", "heading": "#6897BB",
        "marker": "#B983E0", "bullet": "#B983E0", "ordered": "#B983E0", "quote": "#9AA0A8",
        "rule": "#9499A2", "fence": "#9499A2", "code": "#8FD0A0", "code_background": "#353338",
        "code_inline": "#8FD0A0", "link": "#6897BB",
        "breakpoint": "#E5534B", "execution": "#4B4424",
        "variable": "#D4A574", "attribute": "#C5C86E",
    },
}

OVERRIDES: Dict[str, Dict[str, Dict[str, str]]] = {
    "blend": {"light": {}, "dark": {}},
    "classic": {
        "light": {"keyword": "#0033B3", "marker": "#0033B3", "bullet": "#0033B3", "ordered": "#0033B3",
                  "accent": "#0033B3", "comment": "#6F6F6F", "regexp": "#00627A", "engine": "#00627A",
                  "heading": "#1750EB"},
        "dark": {"keyword": "#CF8E6D", "marker": "#CF8E6D", "bullet": "#CF8E6D", "ordered": "#CF8E6D",
                 "accent": "#CF8E6D", "comment": "#9499A2", "number": "#2AACB8", "regexp": "#D19A66",
                 "engine": "#2AACB8", "heading": "#D19A66"},
    },
    "eclipse": {
        "light": {"keyword": "#7F0055", "marker": "#7F0055", "bullet": "#7F0055", "ordered": "#7F0055",
                  "accent": "#7F0055", "heading": "#7F0055", "string": "#2A00FF", "comment": "#3F7F5F",
                  "number": "#0000C0", "operator": "#000000"},
        "dark": {"keyword": "#C792EA", "marker": "#C792EA", "bullet": "#C792EA", "ordered": "#C792EA",
                 "accent": "#C792EA", "heading": "#C792EA", "string": "#CE9178", "comment": "#7EA66A",
                 "number": "#B5CEA8", "regexp": "#D7BA7D", "operator": "#D4D4D4", "engine": "#4EC9B0"},
    },
}


def palette(mode: str = "light", scheme: str = "blend") -> Dict[str, str]:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if scheme not in SCHEMES:
        raise ValueError(f"unknown color scheme {scheme!r}")
    colors = dict(BASE[mode])
    colors.update(OVERRIDES[scheme][mode])
    return colors


def tag_properties(colors: Dict[str, str]) -> Dict[str, Dict[str, object]]:
    """Text-tag properties per highlight style (keys are GtkTextTag property names)."""
    return {
        "keyword": {"foreground": colors["keyword"], "weight": 700},
        "string": {"foreground": colors["string"]},
        "comment": {"foreground": colors["comment"], "style": "italic"},
        "number": {"foreground": colors["number"]},
        "regexp": {"foreground": colors["regexp"]},
        "operator": {"foreground": colors["operator"]},
        "engine": {"foreground": colors["engine"], "weight": 700},
        "error": {"background": colors["error_background"]},
        "heading": {"foreground": colors["heading"], "weight": 800},
        "marker": {"foreground": colors["marker"], "weight": 700},
        "bullet": {"foreground": colors["bullet"]},
        "ordered": {"foreground": colors["ordered"]},
        "quote": {"foreground": colors["quote"], "style": "italic"},
        "rule": {"foreground": colors["rule"]},
        "fence": {"foreground": colors["fence"]},
        "code": {"foreground": colors["code"], "background": colors["code_background"]},
        "code-inline": {"foreground": colors["code_inline"]},
        "bold": {"weight": 700},
        "italic": {"style": "italic"},
        "link": {"foreground": colors["link"], "underline": True},
        "variable": {"foreground": colors["variable"]},
        "attribute": {"foreground": colors["attribute"]},
        "current-line": {"background": colors["current_line"]},
    }


STYLE_NAMES = tuple(tag_properties(BASE["light"]).keys())


# the stripe of a toast that tells something went wrong (error), may go wrong (warning) or is only a hint: the same in every mode and
# scheme, as the colours of the languages are; the other kinds (information, documentation, templates) take the accent of the palette
TOAST_COLORS = {"error": "#D64545", "warning": "#E08A1E", "hint": "#8A8A8A"}


def language_css() -> List[str]:
    """The rules that give the language of a file its colour (``ogmkdev/langcolors.py``): the stripe of the documentation of a
    declaration (the left edge of its toast), and the stripe on the top of the tab of a file, thin on a tab that is behind and thick
    on the one that is shown. The tab of a file fills the whole tab of the notebook (the pane has no padding of its own): the box
    of it is clear, so what the notebook draws on its tab (the hover, the line under the tab that is shown) is seen through it."""
    rules = ["notebook.ogmkdev-editor-pane > header.top tab { padding: 0; }",
             ".ogmkdev-tab { padding: 4px 12px; background-color: transparent; }"]
    for key, colour in langcolors.COLORS.items():
        name = langcolors.css_class(key)
        rules += [f".ogmkdev-toast.{name} {{ border-left-color: {colour}; }}",
                  f"notebook > header tab .ogmkdev-tab.{name} {{ box-shadow: inset 0 2px alpha({colour}, 0.55); }}",
                  f"notebook > header tab:checked .ogmkdev-tab.{name} {{ box-shadow: inset 0 3px {colour}; }}"]
    return rules


def css(colors: Dict[str, str]) -> str:
    """Widget colors and shapes: window chrome (menus, toolbar, tabs, panels) and the text areas.

    The look is flat: no bevels, no heavy borders. Buttons, tabs and menu entries have no border until they are hovered, a hairline
    in the border colour separates the parts, the corners are rounded a little, and the state of a widget is a tint of the text
    colour (hover) or of the accent (selection, menu entry under the pointer, open menu, active tab), so the same rules fit the
    light and the dark palette. Colours only come from ``colors``."""
    chrome = f"background-color: {colors['chrome']}; color: {colors['chrome_text']}; border-color: {colors['chrome_border']};"
    field = f"background-color: {colors['background']}; color: {colors['foreground']};"
    selected = f"background-color: {colors['selection']}; color: {colors['foreground']};"
    text, line, accent = colors["foreground"], colors["chrome_border"], colors["accent"]
    hover, pressed, tint = f"alpha({text}, 0.09)", f"alpha({text}, 0.16)", f"alpha({accent}, 0.20)"
    # Where the frame draws the look itself, what the theme of the system paints is switched off: a dark theme gives the menu bar an
    # image, the popups a frame and a shadow, and that showed in the light mode (the colours alone do not cover an image).
    plain = "background-image: none; border-image: none; outline: none; text-shadow: none;"
    bare = plain + " box-shadow: none;"
    return "\n".join([
        # ---- colours
        "scrolledwindow, viewport, grid { " + chrome + " }",
        "window, .background, dialog, popover contents, popover > arrow, menubar, toolbar, notebook > header, statusbar, "
        "paned > separator, button, label, box { " + chrome + " }",
        # what a system theme may paint on these (an image, a frame, a shadow) is not wanted: the colours above are the look
        f"window, .background, dialog, menubar, toolbar, notebook > header, statusbar {{ {plain} }}",
        "entry, searchentry, list, listbox, treeview, treeview.view { " + field + " }",
        "row:selected, treeview.view:selected { " + selected + " }",
        f"textview text {{ {field} }}",
        f"textview border {{ background-color: {colors['gutter_background']}; "
        f"color: {colors['gutter_foreground']}; }}",
        # ---- shapes: the colour rules above paint labels and boxes too, so what sits on a button or an entry is transparent
        "button label, button box, button image, modelbutton label, modelbutton box, menubar > item label, "
        "notebook > header tab label, notebook > header tab box { background-color: transparent; }",
        # buttons: flat, a tint on hover and while pressed; a button that is not flat (a dialog's) has a hairline
        "button { background-image: none; box-shadow: none; border: 1px solid transparent; border-radius: 4px; "
        "min-height: 0; min-width: 0; padding: 3px 8px; background-color: transparent; }",
        f"button:not(.flat) {{ border-color: {line}; background-color: alpha({text}, 0.04); }}",
        f"button:hover {{ background-color: {hover}; }}",
        f"button:active, button:checked {{ background-color: {pressed}; }}",
        "button:disabled { opacity: 0.45; }",
        # a few choices as buttons side by side (the settings dialog): one hairline between two of them, the chosen one has the accent
        f".ogmkdev-segmented button {{ border: 1px solid {line}; border-radius: 0; background-color: alpha({text}, 0.04); }}",
        ".ogmkdev-segmented button:not(:first-child) { margin-left: -1px; }",
        ".ogmkdev-segmented button:first-child { border-top-left-radius: 4px; border-bottom-left-radius: 4px; }",
        ".ogmkdev-segmented button:last-child { border-top-right-radius: 4px; border-bottom-right-radius: 4px; }",
        f".ogmkdev-segmented button:hover {{ background-color: {hover}; }}",
        f".ogmkdev-segmented button:checked {{ background-color: alpha({accent}, 0.30); border-color: {accent}; }}",
        f"button:focus-visible {{ outline: 2px solid alpha({accent}, 0.6); outline-offset: -2px; }}",
        # entries (the magnifier and the clear button of a search field are painted in the colour of the text, a little dimmed)
        f"entry, searchentry {{ border: 1px solid {line}; border-radius: 4px; box-shadow: none; min-height: 0; "
        f"padding: 3px 6px; }}",
        f"entry image, searchentry image {{ color: alpha({text}, 0.7); }}",
        f"entry:focus-within, searchentry:focus-within {{ border-color: {accent}; outline: none; "
        f"box-shadow: 0 0 0 1px alpha({accent}, 0.35); }}",
        # spin buttons: one field with a hairline, its two buttons divided by hairlines
        f"spinbutton {{ {field} border: 1px solid {line}; border-radius: 4px; box-shadow: none; }}",
        f"spinbutton:focus-within {{ border-color: {accent}; box-shadow: 0 0 0 1px alpha({accent}, 0.35); }}",
        "spinbutton > text { background-color: transparent; border: none; box-shadow: none; min-height: 0; "
        "padding: 3px 6px; }",
        f"spinbutton > button {{ border: none; border-left: 1px solid {line}; border-radius: 0; "
        f"background-color: transparent; }}",
        # check marks and radio buttons take the accent when they are on
        f"check, radio {{ {field} background-image: none; border: 1px solid {line}; box-shadow: none; "
        f"min-width: 14px; min-height: 14px; }}",
        f"check {{ border-radius: 3px; }}",
        f"check:hover, radio:hover {{ border-color: {accent}; }}",
        f"check:checked, check:indeterminate, radio:checked, radio:indeterminate {{ background-color: {accent}; "
        f"border-color: {accent}; color: {colors['background']}; }}",
        # switches: a pill with a hairline; when it is on the pill takes the accent, and the slider stays the colour of the page
        f"switch {{ background-image: none; background-color: alpha({text}, 0.12); border: 1px solid {line}; "
        f"border-radius: 12px; box-shadow: none; outline: none; padding: 0; margin: 0; }}",
        f"switch:checked {{ background-color: {accent}; border-color: {accent}; }}",
        f"switch slider {{ background-image: none; background-color: {colors['background']}; border: 1px solid {line}; "
        f"border-radius: 50%; box-shadow: none; min-width: 16px; min-height: 16px; margin: 2px; }}",
        f"switch:checked slider {{ border-color: {colors['background']}; }}",
        "switch:disabled { opacity: 0.45; }",
        # progress and levels
        f"progressbar > trough, levelbar > trough {{ background-color: alpha({text}, 0.12); border: none; "
        f"border-radius: 3px; min-height: 6px; box-shadow: none; }}",
        f"progressbar > trough > progress, levelbar block.filled {{ background-color: {accent}; border: none; "
        f"border-radius: 3px; min-height: 6px; box-shadow: none; }}",
        f"levelbar block.empty {{ background-color: transparent; border: none; }}",
        # the tooltips of the frame (GTK's are a dark bubble on every palette)
        f"tooltip, tooltip.background {{ background-color: {colors['chrome']}; color: {colors['chrome_text']}; "
        f"border: 1px solid {line}; border-radius: 4px; box-shadow: 0 2px 8px alpha(#000000, 0.2); }}",
        # the toasts next to the mouse (documentation, errors, hints): a square card with a hairline and a stripe in the colour of its
        # kind, its links in the accent; the popover around it is clear, as the popups of the menus are
        f"popover.ogmkdev-toast-popover, popover.ogmkdev-toast-popover > contents {{ {bare} background-color: transparent; "
        f"border: none; border-radius: 0; padding: 0; margin: 0; }}",
        f".ogmkdev-toast {{ {bare} background-color: {colors['chrome']}; color: {colors['chrome_text']}; border: 1px solid {line}; "
        f"border-left-width: 4px; border-radius: 0; padding: 6px 10px; margin: 3px; box-shadow: 0 2px 8px alpha(#000000, 0.2); }}",
        *[f".ogmkdev-toast-{kind} {{ border-left-color: {colour}; }}" for kind, colour in TOAST_COLORS.items()],
        f".ogmkdev-toast-info, .ogmkdev-toast-doc, .ogmkdev-toast-template {{ border-left-color: {accent}; }}",
        *language_css(),
        # what is wrong with the answer to a question (the line under the entry of a dialog that asks for a name): the colour of the
        # stripe of an error toast
        f".ogmkdev-problem {{ color: {TOAST_COLORS['error']}; }}",
        ".ogmkdev-toast-title { font-weight: bold; }",
        ".ogmkdev-toast-doc .ogmkdev-toast-title { font-family: monospace; }",
        ".ogmkdev-toast-code { font-family: monospace; }",
        f".ogmkdev-toast-body {{ color: alpha({colors['chrome_text']}, 0.85); }}",
        # the words of the text that lead on (the types, @see, {@link}) are links in the accent
        f".ogmkdev-toast-body link, .ogmkdev-toast-body link:link, .ogmkdev-toast-body link:visited {{ color: {accent}; }}",
        f".ogmkdev-toast-body link:hover {{ background-color: {tint}; }}",
        f"button.ogmkdev-toast-link {{ {bare} background-color: transparent; border: none; border-radius: 3px; padding: 0 2px; "
        f"min-height: 0; color: {accent}; }}",
        "button.ogmkdev-toast-link label { text-decoration: underline; }",
        f"button.ogmkdev-toast-link:hover {{ background-color: {tint}; }}",
        ".ogmkdev-toast-links, .ogmkdev-toast-links flowboxchild { padding: 0; margin: 0; min-height: 0; }",
        ".ogmkdev-toast-trail { margin: 0 3px; }",
        # a notebook has no frame of its own (a theme draws one on a notebook of the class 'frame'): the dividers of the panes and the
        # tab bars have the hairlines
        f"notebook, notebook.frame, notebook > stack {{ {bare} border: none; border-radius: 0; }}",
        # the tabs: no frames and no separators, a line of the accent under the tab that is shown
        # (the handle of a paned reaches into the first pixels of the tab bar below it, 9 pixels around its line: the tabs start
        # below that, or the press on a tab would drag the divider and not the tab)
        "notebook > header { border: none; box-shadow: none; padding: 0; min-height: 0; }",
        "notebook > header.top { padding-top: 4px; }",
        f"notebook > header.top {{ border-bottom: 1px solid {line}; }}",
        f"notebook > header.bottom {{ border-top: 1px solid {line}; }}",
        f"notebook > header.left {{ border-right: 1px solid {line}; }}",
        f"notebook > header.right {{ border-left: 1px solid {line}; }}",
        "notebook > header tab { border: none; border-radius: 0; box-shadow: none; background-color: transparent; "
        "background-image: none; min-height: 22px; min-width: 0; padding: 4px 12px; margin: 0; }",
        f"notebook > header tab:hover {{ background-color: {hover}; }}",
        f"notebook > header.top tab:checked {{ box-shadow: inset 0 -2px {accent}; }}",
        f"notebook > header.bottom tab:checked {{ box-shadow: inset 0 2px {accent}; }}",
        f"notebook > header.left tab:checked {{ box-shadow: inset -2px 0 {accent}; }}",
        f"notebook > header.right tab:checked {{ box-shadow: inset 2px 0 {accent}; }}",
        "notebook > header tab button { padding: 1px; min-height: 0; min-width: 0; margin: 0 0 0 4px; }",
        # the arrows that scroll a tab bar that is too short take the colour of the text, not of the theme of the system
        f"notebook > header arrow {{ {bare} background-color: transparent; border: none; color: {text}; }}",
        f"notebook > header arrow:hover {{ background-color: {hover}; }}",
        # the dividers (between the buttons of the toolbar, between panes) are a hairline in the colour of the border
        f"separator {{ {bare} background-color: {line}; border: none; }}",
        # the dividers between panes are a hairline (a handle that is wide has a hairline in the middle)
        f"paned > separator {{ min-width: 1px; min-height: 1px; border: none; background-image: none; "
        f"background-color: {line}; }}",
        f"paned.horizontal > separator.wide {{ min-width: 5px; background-color: transparent; "
        f"background-image: linear-gradient(to right, transparent 2px, {line} 2px, {line} 3px, transparent 3px); }}",
        f"paned.vertical > separator.wide {{ min-height: 5px; background-color: transparent; "
        f"background-image: linear-gradient(to bottom, transparent 2px, {line} 2px, {line} 3px, transparent 3px); }}",
        # the menu bar and the menus: rounded entries with a tint of the accent, a hairline around the popup
        f"menubar {{ {bare} padding: 0 4px; margin: 0; border: none; border-radius: 0; min-height: 0; }}",
        f"menubar > item {{ {bare} border: none; border-radius: 4px; padding: 3px 10px; margin: 2px 0; min-height: 0; }}",
        f"menubar > item:hover, menubar > item:checked {{ background-color: {tint}; }}",
        # a popup is a surface of its own: only its bubble ('contents') is drawn, the popover around it is clear, so that no frame or
        # square of the colour of the chrome shows around the rounded corners, over the editor
        f"popover, popover.background, popover.menu {{ {bare} background-color: transparent; border: none; border-radius: 0; }}",
        f"popover > arrow {{ {bare} border: 1px solid {line}; }}",
        f"popover.menu > contents {{ {plain} background-color: {colors['chrome']}; border: 1px solid {line}; "
        f"border-radius: 8px; padding: 4px; box-shadow: 0 2px 8px alpha(#000000, 0.16); }}",
        f"popover.menu modelbutton {{ {bare} border: none; border-radius: 4px; padding: 4px 10px; min-height: 0; min-width: 0; }}",
        # (:selected is the entry the keyboard is on; GTK's own theme paints it light grey with black text, whatever the palette)
        f"popover.menu modelbutton:hover, popover.menu modelbutton:focus, popover.menu modelbutton:selected "
        f"{{ background-color: {tint}; color: {text}; }}",
        f"popover.menu separator {{ {bare} min-height: 1px; margin: 4px 2px; background-color: {line}; }}",
        # the bar of a window that has one of its own (the About dialog) and its controls: flat buttons whose glyph is in the colour
        # of the text. A theme may paint them as coloured dots and show the glyph under the pointer only, which left an empty box.
        f"window.solid-csd {{ {bare} border: 1px solid {line}; border-radius: 0; }}",
        f"headerbar {{ {bare} background-color: {colors['chrome']}; border: none; border-bottom: 1px solid {line}; "
        f"border-radius: 0; min-height: 0; }}",
        f"windowcontrols button {{ {bare} background-color: transparent; border: 1px solid transparent; border-radius: 4px; "
        f"min-width: 20px; min-height: 20px; padding: 2px; margin: 0 2px; color: {colors['chrome_text']}; }}",
        f"windowcontrols button:hover {{ background-color: {hover}; }}",
        f"windowcontrols button:active {{ background-color: {pressed}; }}",
        f"windowcontrols button image {{ {plain} opacity: 1; background-color: transparent; color: {colors['chrome_text']}; "
        f"-gtk-icon-size: 16px; min-width: 16px; min-height: 16px; }}",
        "",
    ])


def _linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _linear(red) + 0.7152 * _linear(green) + 0.0722 * _linear(blue)


def contrast_ratio(first: str, second: str) -> float:
    """WCAG contrast ratio between two #RRGGBB colors (1.0 to 21.0)."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)
