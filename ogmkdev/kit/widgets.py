"""Widgets: the tool widgets of the IDE (panels such as Files, Problems or Tests) and where they sit.

This kit holds the layout as plain data, so a part that adds a tool describes it in a few lines and the rule of the layout
is written down once:

* a widget sits on a **side** of the editor (``left``, ``bottom`` or ``right``), or in a ``window`` of its own;
* a widget is **pinned** when it must stay on its side: it can neither be moved to another side nor torn out into a window;
* a widget can be **hidden** and shown again without losing its place, and a whole side can be **collapsed**;
* the widgets of a side have an order, and one of them is on top.

``Layout.snapshot`` and ``Layout.restore`` turn the layout into plain data and back, so the facade can keep it between
sessions. The kit knows nothing of GTK: ``ogmkdev.manage.widgets`` shows the layout.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

from . import Failure, failed

SIDES = ("left", "bottom", "right")
WINDOW = "window"  # a widget torn out of the frame lives in a window of its own


@dataclass(frozen=True)
class Widget:
    """The description of a tool widget."""

    name: str                 # its id: "files", "problems"
    title: str                # what its tab shows
    side: str = "bottom"      # the side it sits on by default
    pinned: bool = False      # fixed to its side: it cannot be moved
    order: int = 100          # its place among the widgets of its side by default; the lower comes first
    icon: str = ""            # the name of its icon
    description: str = ""     # one line for the overview


class Layout:
    """Where the widgets are, which ones are shown, and which one is on top on each side."""

    def __init__(self, widgets: Iterable[Widget] = ()) -> None:
        self._widgets: Dict[str, Widget] = {}
        self._side: Dict[str, str] = {}
        self._rank: Dict[str, float] = {}   # the place within the side: lower first
        self._hidden: set = set()
        self._collapsed: set = set()
        self._top: Dict[str, str] = {}
        self._came_from: Dict[str, Tuple[str, float]] = {}   # where a widget in a window was: its side and its place
        for widget in widgets:
            self.add(widget)

    # ------------------------------------------------------------------------------------------ the widgets

    def add(self, widget: Widget) -> Union[Widget, Failure]:
        """Takes a widget in, on its default side. A name that is taken or a side that does not exist is refused."""
        if widget.name in self._widgets:
            return failed(f"there is a widget {widget.name!r} already")
        if widget.side not in SIDES:
            return failed(f"side is one of {SIDES}, not {widget.side!r}")
        self._widgets[widget.name] = widget
        self._side[widget.name] = widget.side
        self._rank[widget.name] = float(widget.order)
        return widget

    def remove(self, name: str) -> bool:
        if name not in self._widgets:
            return False
        for table in (self._widgets, self._side, self._rank):
            del table[name]
        self._hidden.discard(name)
        self._came_from.pop(name, None)
        for side, top in list(self._top.items()):
            if top == name:
                del self._top[side]
        return True

    def widget(self, name: str) -> Optional[Widget]:
        return self._widgets.get(name)

    def names(self) -> List[str]:
        return list(self._widgets)

    def __contains__(self, name: str) -> bool:
        return name in self._widgets

    # ---------------------------------------------------------------------------------------------- places

    def side_of(self, name: str) -> Optional[str]:
        return self._side.get(name)

    def on(self, side: str) -> Tuple[str, ...]:
        """The widgets of a side in their order, hidden ones included."""
        names = [name for name, where in self._side.items() if where == side]
        return tuple(sorted(names, key=lambda name: (self._rank[name], name)))

    def shown_on(self, side: str) -> Tuple[str, ...]:
        """The widgets of a side that are shown."""
        return tuple(name for name in self.on(side) if name not in self._hidden)

    def can_move(self, name: str) -> bool:
        """Whether the widget can leave its side: a pinned widget cannot."""
        widget = self._widgets.get(name)
        return widget is not None and not widget.pinned

    def accepts(self, name: str) -> Tuple[str, ...]:
        """The sides a widget can be dropped on while it is dragged: all of them, empty or collapsed ones too, unless the
        widget is pinned (then none)."""
        return SIDES if self.can_move(name) else ()

    def move(self, name: str, side: str, index: Optional[int] = None) -> Union[str, Failure]:
        """Puts the widget on a side (or in a window), at the place ``index`` among the widgets there, at the end
        without one. A pinned widget stays where it is. Moving a hidden widget does not show it."""
        if name not in self._widgets:
            return failed(f"there is no widget {name!r}")
        if side not in SIDES + (WINDOW,):
            return failed(f"side is one of {SIDES + (WINDOW,)}, not {side!r}")
        if not self.can_move(name) and side != self._side[name]:
            return failed(f"{name!r} is pinned to {self._side[name]!r}")
        if side == WINDOW and self._side[name] != WINDOW:
            self._came_from[name] = (self._side[name], self._rank[name])  # a window gives it back to this place
        elif side != WINDOW:
            self._came_from.pop(name, None)
        self._side[name] = side
        others = [other for other in self.on(side) if other != name]
        place = len(others) if index is None else max(0, min(index, len(others)))
        others.insert(place, name)
        for position, other in enumerate(others):
            self._rank[other] = float(position)
        if side in SIDES and name not in self._hidden:
            self._top.setdefault(side, name)
        return side

    def back(self, name: str) -> Union[str, Failure]:
        """Takes a widget that is in a window back to the side it came from, to the place it had there among the widgets that
        are there now (its default side and place when it does not know where it came from)."""
        if name not in self._widgets:
            return failed(f"there is no widget {name!r}")
        if self._side[name] != WINDOW:
            return failed(f"{name!r} is not in a window")
        widget = self._widgets[name]
        side, rank = self._came_from.pop(name, (widget.side, float(widget.order)))
        index = sum(1 for other in self.on(side) if self._rank[other] < rank)
        return self.move(name, side, index)

    def reorder(self, name: str, index: int) -> Union[str, Failure]:
        """Moves the widget within its side. A pinned widget can be reordered: it only stays on its side."""
        if name not in self._widgets:
            return failed(f"there is no widget {name!r}")
        return self.move(name, self._side[name], index)

    # ------------------------------------------------------------------------------------------ visibility

    def is_shown(self, name: str) -> bool:
        return name in self._widgets and name not in self._hidden

    def hide(self, name: str) -> bool:
        """Hides the widget (it keeps its place); whether it was shown."""
        if name not in self._widgets or name in self._hidden:
            return False
        self._hidden.add(name)
        side = self._side[name]
        if self._top.get(side) == name:
            shown = self.shown_on(side)
            if shown:
                self._top[side] = shown[0]
            else:
                del self._top[side]
        return True

    def show(self, name: str) -> bool:
        """Shows the widget again, on top of its side, and opens the side if it was collapsed; whether it was hidden."""
        if name not in self._widgets:
            return False
        was_hidden = name in self._hidden
        self._hidden.discard(name)
        side = self._side[name]
        self._top[side] = name
        self._collapsed.discard(side)
        return was_hidden

    def toggle(self, name: str) -> bool:
        """Hides a shown widget and shows a hidden one; whether it is shown now."""
        if self.is_shown(name):
            self.hide(name)
        else:
            self.show(name)
        return self.is_shown(name)

    def collapse(self, side: str) -> None:
        """Closes a whole side: its widgets keep their state and come back with ``expand``."""
        if side in SIDES:
            self._collapsed.add(side)

    def expand(self, side: str) -> None:
        self._collapsed.discard(side)

    def side_is_open(self, side: str) -> bool:
        """Whether the side takes room: it is not collapsed and has a shown widget."""
        return side not in self._collapsed and bool(self.shown_on(side))

    def top_of(self, side: str) -> Optional[str]:
        """The widget that is on top of a side: the selected tab."""
        top = self._top.get(side)
        if top in self.shown_on(side):
            return top
        shown = self.shown_on(side)
        return shown[0] if shown else None

    def select(self, name: str) -> bool:
        """Puts the widget on top of its side (it must be shown); whether it could."""
        if not self.is_shown(name):
            return False
        self._top[self._side[name]] = name
        return True

    # ------------------------------------------------------------------------------------------ the state

    def reset(self) -> None:
        """Every widget goes back to its default side and place, all are shown, no side is collapsed."""
        for name, widget in self._widgets.items():
            self._side[name] = widget.side
            self._rank[name] = float(widget.order)
        self._hidden.clear()
        self._collapsed.clear()
        self._top.clear()
        self._came_from.clear()

    def snapshot(self) -> Dict[str, Any]:
        """The layout as plain data (JSON): where each widget is, which are hidden, which sides are collapsed."""
        return {
            "sides": {side: list(self.on(side)) for side in SIDES + (WINDOW,)},
            "hidden": sorted(self._hidden),
            "collapsed": sorted(self._collapsed),
            "top": dict(self._top),
        }

    def restore(self, data: Any) -> Union[None, Failure]:
        """Takes a layout of ``snapshot`` back. Widgets it does not know are left out, widgets it lacks stay where they
        are, a pinned widget stays on its side, and a widget that was in a window returns to its default side."""
        if not isinstance(data, dict) or not isinstance(data.get("sides"), dict):
            return failed("expected a layout with sides")
        for side in SIDES:
            names = [name for name in data["sides"].get(side, []) if name in self._widgets]
            for index, name in enumerate(names):
                widget = self._widgets[name]
                if widget.pinned and widget.side != side:
                    continue
                self._side[name] = side
                self._rank[name] = float(index)
        self._hidden = {name for name in data.get("hidden", []) if name in self._widgets}
        self._collapsed = {side for side in data.get("collapsed", []) if side in SIDES}
        self._top = {side: name for side, name in dict(data.get("top", {})).items()
                     if side in SIDES and name in self._widgets and self._side.get(name) == side}
        for name in data["sides"].get(WINDOW, []):
            if name in self._widgets and self._side[name] == WINDOW:
                self._side[name] = self._widgets[name].side
        return None

    def describe(self) -> List[str]:
        """The layout as lines of text, for the overview."""
        lines = []
        for side in SIDES + (WINDOW,):
            names = self.on(side)
            if not names and side == WINDOW:
                continue
            state = "collapsed" if side in self._collapsed else ("open" if self.side_is_open(side) else "empty")
            parts = []
            for name in names:
                mark = ("*" if self.top_of(side) == name else "") + ("!" if self._widgets[name].pinned else "")
                parts.append(f"{name}{mark}{'(hidden)' if name in self._hidden else ''}")
            lines.append(f"{side:<7} [{state}] " + ", ".join(parts))
        return lines
