"""The widgets facade: the tool widgets of the application, their layout, and the toolkit that shows them.

The layout is the model of ``ogmkdev.kit.widgets`` (sides, pinned, hidden, collapsed). The toolkit (GTK in the frame) is a
``Shell``: it has one job, ``render(layout)``, which makes what is on the screen match the layout. The facade changes the
layout and has the shell render it, and when the user drags a tab to another side the shell tells the facade
(``observe``) and the layout follows. The layout is kept between sessions in the global storage.

Hide and show never lose a widget's place: a hidden widget is only not rendered. A pinned widget cannot be dragged to another
side or out into a window, and a widget can always be dropped on a side that is empty or collapsed (``drop_targets``).
"""

from __future__ import annotations

from typing import Any, List, Optional, Protocol, Tuple, Union

from ..kit import Failure, failed
from ..kit.widgets import SIDES, Layout, Widget
from .storage import Storage


class Shell(Protocol):
    """What shows the layout."""

    def render(self, layout: Layout) -> None:
        """Makes the screen match the layout: each side holds its shown widgets in order, the top one selected; a side with
        nothing to show is closed, or (while a tab is being dragged) shown as a place to drop it."""


class Widgets:
    def __init__(self, layout: Optional[Layout] = None, shell: Optional[Shell] = None,
                 storage: Optional[Storage] = None) -> None:
        self.layout = layout or Layout()
        self.shell = shell
        self.storage = storage
        self.autosave = storage is not None
        self._saved: Optional[dict] = None   # the layout that was loaded: a widget that registers later finds its place in it

    # --------------------------------------------------------------------------------------------- the shell

    def attach(self, shell: Shell) -> None:
        """The toolkit that shows the layout from now on; it renders at once."""
        self.shell = shell
        self._render()

    def _render(self) -> None:
        if self.shell is not None:
            self.shell.render(self.layout)

    def _changed(self, render: bool = True, save: bool = True) -> None:
        if render:
            self._render()
        if save and self.autosave:
            self.save()

    # ------------------------------------------------------------------------------------------- the widgets

    def register(self, widget: Widget) -> Union[Widget, Failure]:
        """A part of the program adds a tool widget (on its default side, unless a saved layout puts it elsewhere)."""
        added = self.layout.add(widget)
        if not isinstance(added, Failure):
            self._apply_saved(widget.name)
            self._render()
        return added

    def _apply_saved(self, name: str) -> None:
        """A widget that registers after the layout was loaded (an extension's) takes the place the saved layout gave it:
        its side and its position among the widgets that are there, hidden or not, and on top if it was."""
        saved = self._saved
        if not saved:
            return
        for side in SIDES:
            names = saved["sides"].get(side, [])
            if name in names:
                before = [other for other in names[:names.index(name)] if self.layout.side_of(other) == side]
                self.layout.move(name, side, len(before))  # a pinned widget stays on its own side: the move is refused
                if saved.get("top", {}).get(side) == name:
                    self.layout.select(name)
        if name in saved.get("hidden", []):
            self.layout.hide(name)

    def names(self) -> List[str]:
        return self.layout.names()

    def show(self, name: str) -> bool:
        """Shows the widget on top of its side (the side opens if it was collapsed); whether it was hidden. A widget that is
        shown on top already changes nothing, and showing another tab on top is not worth a write of the layout file."""
        if name not in self.layout:
            return False
        side = self.layout.side_of(name)
        before = (self.layout.is_shown(name), self.layout.side_is_open(side), self.layout.top_of(side))
        was_hidden = self.layout.show(name)
        after = (True, self.layout.side_is_open(side), self.layout.top_of(side))
        if before != after:
            self._changed(save=before[:2] != after[:2])
        return was_hidden

    def hide(self, name: str) -> bool:
        hidden = self.layout.hide(name)
        if hidden:
            self._changed()
        return hidden

    def toggle(self, name: str) -> bool:
        """Hides a shown widget and shows a hidden one; whether it is shown now."""
        shown = self.layout.toggle(name)
        self._changed()
        return shown

    def select(self, name: str) -> bool:
        selected = self.layout.select(name)
        if selected:
            self._render()
        return selected

    def is_shown(self, name: str) -> bool:
        return self.layout.is_shown(name)

    # --------------------------------------------------------------------------------------------- the sides

    def collapse(self, side: str) -> None:
        self.layout.collapse(side)
        self._changed()

    def expand(self, side: str) -> None:
        self.layout.expand(side)
        self._changed()

    def toggle_side(self, side: str) -> bool:
        """Closes an open side and opens a closed one; whether it is open now. A side with nothing shown cannot open."""
        if self.layout.side_is_open(side):
            self.collapse(side)
        else:
            self.expand(side)
        return self.layout.side_is_open(side)

    def move(self, name: str, side: str, index: Optional[int] = None) -> Union[str, Failure]:
        """Puts a widget on a side (or into a window) from the program. A pinned widget stays."""
        moved = self.layout.move(name, side, index)
        if not isinstance(moved, Failure):
            self._changed()
        return moved

    def place(self, name: str, side: str, index: Optional[int] = None) -> Union[str, Failure]:
        """Puts a widget on a side and shows it there on top, the side opening if it was closed: what a drop on a side that has
        no tab bar to drop on does (the toolkit cannot make the move itself, so the shell renders it). A hidden widget is
        shown by it. A pinned widget stays where it is."""
        moved = self.layout.move(name, side, index)
        if isinstance(moved, Failure):
            return moved
        if side in SIDES:
            self.layout.show(name)
        self._changed()
        return moved

    def back(self, name: str) -> Union[str, Failure]:
        """A widget in a window of its own goes back to the side it came from, in its place there, and is shown on top (the
        window was closed, or the user asked for it)."""
        moved = self.layout.back(name)
        if isinstance(moved, Failure):
            return moved
        self.layout.show(name)
        self._changed()
        return moved

    def observe(self, name: str, side: str, index: Optional[int] = None, among_shown: bool = False) -> Union[str, Failure]:
        """The toolkit reports that the user moved a widget (dragged a tab): the layout follows, nothing is rendered
        again. A move the layout refuses (a pinned widget) answers with the reason, and the shell puts the widget back.

        A toolkit counts the tabs it shows, and the layout counts the hidden widgets too: with ``among_shown`` the index is the
        place among the shown widgets of the side (what the tab bar says), and the layout puts the widget there without
        moving the hidden ones past it."""
        if among_shown and index is not None:
            index = self._place_among_all(name, side, index)
        moved = self.layout.move(name, side, index)
        if isinstance(moved, Failure):
            self._render()
        else:
            if side in SIDES:
                # what is dropped on a side that was collapsed opens it, and it is the tab that shows there
                self.layout.expand(side)
                self.layout.select(name)
            self._changed(render=False)
        return moved

    def _place_among_all(self, name: str, side: str, shown_index: int) -> int:
        """The index in the whole order of a side (hidden widgets included) for a place among the shown widgets."""
        others = [other for other in self.layout.on(side) if other != name]
        shown = [other for other in others if self.layout.is_shown(other)]
        if shown_index >= len(shown):
            return len(others)
        return others.index(shown[max(0, shown_index)])

    def observe_select(self, name: str) -> bool:
        """The toolkit reports that the user selected a tab: the widget is on top of its side now, nothing is rendered and
        nothing is saved (a click on a tab is not a change of the layout worth a file write)."""
        return self.layout.select(name)

    def drop_targets(self, name: str) -> Tuple[str, ...]:
        """The sides a dragged widget can be dropped on: all of them, empty or collapsed ones too, none for a pinned one."""
        return self.layout.accepts(name)

    def reset(self) -> None:
        """View > Restore Panels: every widget on its default side and place, all shown, nothing collapsed."""
        self.layout.reset()
        self._changed()

    # ------------------------------------------------------------------------------------------- persistence

    def save(self) -> Union[str, Failure]:
        if self.storage is None:
            return failed("there is no storage")
        space = self.storage.namespace("ui", "global")
        return space if isinstance(space, Failure) else space.set("layout", self.layout.snapshot())

    def load(self) -> Union[None, Failure]:
        """Takes the saved layout back (widgets that are not registered yet keep their default; see ``restore`` of the
        layout). Nothing saved is not a failure."""
        if self.storage is None:
            return failed("there is no storage")
        space = self.storage.namespace("ui", "global")
        if isinstance(space, Failure):
            return space
        data = space.get("layout")
        if data is None:
            return None
        restored = self.layout.restore(data)
        if not isinstance(restored, Failure):
            self._saved = data
            self._render()
        return restored

    def describe(self) -> List[str]:
        return self.layout.describe()
