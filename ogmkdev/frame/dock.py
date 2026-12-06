"""The tool panels of the frame, on the widgets facade (``ogmkdev.manage.widgets``) and its GTK shell (``shell.py``).

Every tool of the frame (Files, Run, Console, Problems, ...) is a widget of the layout: it has a name, sits on a side (left,
bottom or right) or in a window of its own, can be hidden and shown again without losing its place, and the layout is kept
between sessions. A part of the frame adds its tool with ``add_tool`` and brings it to the front with ``show_tool``; it never
touches a notebook.

The user moves a tab by dragging it to a side, to another place of its side, or out of the frame into a window; a side that
has no tab bar (it is empty or closed) shows a strip to drop the tab on while a tab is dragged. The tab menu (right-click)
and View > Tool Windows hide and show the tools, View > Panels the three sides. Closing a tool window gives its tabs back to
the sides they came from.
"""

from __future__ import annotations

from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from ..kit import Failure  # noqa: E402
from ..kit.widgets import SIDES, WINDOW, Widget  # noqa: E402

# The tools of the frame: name -> (title of the tab, side it sits on by default, its place there). View > Restore Panels
# puts every tool back to its side and place.
TOOLS = {
    "files": ("Files", "left", 10),
    "run": ("Run", "left", 20),
    "hierarchy": ("Hierarchy", "left", 30),
    "structure": ("Structure", "left", 40),
    "history": ("History", "left", 50),
    "git": ("Git", "left", 60),
    "console": ("Console", "bottom", 10),
    "tests": ("Tests", "bottom", 20),
    "variables": ("Variables", "bottom", 30),
    "problems": ("Problems", "bottom", 40),
    "search": ("Search", "bottom", 50),
    "todo": ("TODO", "bottom", 60),
    "changes": ("Changes", "bottom", 70),
    "preview": ("Preview", "bottom", 80),
    "index": ("Index", "bottom", 90),
    "resources": ("Resources", "bottom", 100),
    "services": ("Services", "bottom", 110),
    "staging": ("Staging", "bottom", 120),
}
PANEL_TITLES = {"left": "Left Panel", "bottom": "Bottom Panel", "right": "Right Panel"}
DEFAULT_LEFT_WIDTH = 380
DEFAULT_EDITOR_HEIGHT = 600


class DockMixin:
    """The tool panels of the frame can be rearranged, hidden and torn out into windows."""

    # ------------------------------------------------------------------------------------------- the tools

    def add_tool(self, name: str, page: Gtk.Widget, title: Optional[str] = None, side: Optional[str] = None,
                 order: Optional[int] = None, pinned: bool = False) -> None:
        """A tool of the frame: its page, shown as a tab on its side. The tools of the frame are in ``TOOLS``; a tool of an
        extension gives its title, side and place."""
        known = TOOLS.get(name)
        title = title or (known[0] if known else name.capitalize())
        side = side or (known[1] if known else "bottom")
        order = order if order is not None else (known[2] if known else 1000)
        self.shell.add(name, title, page)
        added = self.widgets.register(Widget(name, title, side, pinned=pinned, order=order))
        if isinstance(added, Failure):
            raise ValueError(str(added))
        self._add_tool_action(name)
        self._sync_tool_menu()

    def show_tool(self, name: str) -> None:
        """Brings a tool to the front: it is shown if it was hidden, its side opens, its tab is the one on top (a tool in a
        window of its own comes to the front of its window)."""
        self.widgets.show(name)
        if self.widgets.layout.side_of(name) == WINDOW:
            self.shell.reveal(name)

    def hide_tool(self, name: str) -> bool:
        return self.widgets.hide(name)

    def toggle_tool(self, name: str) -> bool:
        """Hides a tool that is shown and shows a hidden one; whether it is shown now."""
        shown = self.widgets.toggle(name)
        if shown and self.widgets.layout.side_of(name) == WINDOW:
            self.shell.reveal(name)
        return shown

    def tool_on_top(self, name: str) -> bool:
        """Whether the tool is what the user sees now: its tab is the one on top and its side is open."""
        return self.shell.is_on_top(name)

    # ----------------------------------------------------------------------------------------------- actions

    def _install_tool_actions(self) -> None:
        """The actions of the tab menu, and the toggles of the three sides in View > Panels."""
        hide = Gio.SimpleAction.new("tool-hide", GLib.VariantType.new("s"))
        hide.connect("activate", lambda _a, parameter: self.hide_tool(parameter.get_string()))
        self.add_action(hide)
        move = Gio.SimpleAction.new("tool-move", GLib.VariantType.new("s"))
        move.connect("activate", lambda _a, parameter: self._move_tool(*parameter.get_string().split("|", 1)))
        self.add_action(move)
        self._panel_actions = {}
        for side in SIDES:
            action = Gio.SimpleAction.new_stateful(f"panel-{side}", None, GLib.Variant.new_boolean(False))
            action.connect("activate", lambda _a, _p, s=side: self.widgets.toggle_side(s))
            self.add_action(action)
            self._panel_actions[side] = action
        self._tool_actions = {}
        self._tool_menu = Gio.Menu()
        self._tool_menu_shape = None

    def _add_tool_action(self, name: str) -> None:
        action = Gio.SimpleAction.new_stateful(f"tool-{name}", None, GLib.Variant.new_boolean(True))
        action.connect("activate", lambda _a, _p, n=name: self.toggle_tool(n))
        self.add_action(action)
        self._tool_actions[name] = action

    def _move_tool(self, name: str, side: str) -> None:
        moved = self.widgets.place(name, side)
        if isinstance(moved, Failure):
            self.set_status(str(moved))

    def _tool_items(self, submenu: Gio.Menu) -> None:
        """The View menu: a check item for each tool, grouped by side, and one for each side."""
        tools = Gio.Menu()
        tools.append_submenu("Tool Windows", self._tool_menu)
        submenu.append_section(None, tools)
        panels = Gio.Menu()
        for side in SIDES:
            panels.append(PANEL_TITLES[side], f"win.panel-{side}")
        submenu.append_section(None, panels)

    def _sync_tool_menu(self) -> None:
        """The items of View > Tool Windows follow the tools and the sides they are on (rebuilt only when that changes)."""
        layout = self.widgets.layout
        shape = tuple((side, name) for side in SIDES + (WINDOW,) for name in layout.on(side))
        if shape == self._tool_menu_shape:
            return
        self._tool_menu_shape = shape
        self._tool_menu.remove_all()
        for side in SIDES + (WINDOW,):
            names = layout.on(side)
            if not names:
                continue
            section = Gio.Menu()
            for name in names:
                section.append(layout.widget(name).title, f"win.tool-{name}")
            label = "Windows" if side == WINDOW else f"{side.capitalize()}"
            self._tool_menu.append_section(label, section)

    def _sync_tool_actions(self, layout) -> None:
        """The marks of the View menu follow the layout (a tool that is shown, a side that is open)."""
        if not hasattr(self, "_tool_actions"):
            return
        for name, action in self._tool_actions.items():
            action.set_state(GLib.Variant.new_boolean(layout.is_shown(name)))
        for side, action in self._panel_actions.items():
            action.set_state(GLib.Variant.new_boolean(layout.side_is_open(side)))
        self._sync_tool_menu()

    # ------------------------------------------------------------------------------------------ the panels

    def restore_panels(self) -> None:
        """View > Restore Panels: every tool goes back to its default side and place, all are shown, the tool windows close,
        and the dividers of the frame return to their default positions. The layout the user made is not kept."""
        self.shell.close_windows()
        self.widgets.reset()
        for paned, position in ((getattr(self, "right_paned", None), DEFAULT_EDITOR_HEIGHT),
                                (getattr(self, "main_paned", None), DEFAULT_LEFT_WIDTH)):
            if paned is not None:
                paned.set_position(position)
        self.set_status("panels restored to the default layout")

    def _return_tool_tabs(self) -> None:
        """The frame closes: the tool windows give their tabs back and close, and the layout is kept."""
        self.shell.close_windows()
        self.widgets.save()
