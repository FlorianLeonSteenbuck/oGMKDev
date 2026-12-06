"""The Staging tab of the frame: the machines of the project, and what runs on them, in the tree element of the project explorer.

The tree is the explorer's (``explorer_tree.py``), but its rows are no folders: a machine has a rack for its symbol, the categories
below it (Pods, Containers) have the symbol of what they hold, a pod is a capsule and a container a cube, and the check mark of the
last column is "running". A click on it starts what is stopped and stops what runs, as the buttons Start and Stop do for the selected
row; that is all the tab can do to a machine, besides asking it again (Refresh). A machine that cannot be reached is one row, with the
reason under it. The bar above the tree has the buttons, a sentence about the selected row and how many machines answer, so that the
tree keeps all the height of a panel that is not tall; what is wrong with a connection is told under the tree, when there is any.

The view asks nobody and keeps no connection: the frame hands it the machines (``show``), and it says what the person did through two
callbacks, ``act(machine, kind, name, action)`` and ``refresh()``. A refresh keeps the selection and the rows the person closed.
"""

from __future__ import annotations

import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ..staging import READY, UNREACHABLE, Machine, Outcome, Thing  # noqa: E402
from . import icons, theme  # noqa: E402
from .explorer_tree import BOLD, COLOUR, EDITABLE, ICON, KEY, NAME, NORMAL, ROLE, ROLE_COLOUR, SHOWN, ExplorerTree  # noqa: E402

HEADINGS = ("Machine", "State", "Running")
HEIGHT = 140
KEY_SEPARATOR = "/"
WARNING = "dialog-warning-symbolic"
NOTHING_SELECTED = "Select a machine, a pod or a container. The check mark in the last column starts and stops it."

Act = Callable[[str, str, str, str], None]


def key_of(machine: str, kind: str = "", name: str = "") -> str:
    """The key of a row: the machine, a category of it (``eu/pods``), or one of its things (``eu/pod/shop``). A machine has no
    separator in its name, so the key tells the row apart whatever a thing is called."""
    return KEY_SEPARATOR.join(part for part in (machine, kind, name) if part)


def word_of(thing: Thing) -> str:
    """What the State column says of a thing: its state, and the code of a container that ended with one."""
    if thing.kind == "container" and thing.state in ("exited", "stopped") and thing.exit_code:
        return f"{thing.state} ({thing.exit_code})"
    return thing.state


class StagingView(Gtk.Box):
    """The tab: buttons, the tree of the machines, and a line about the selected row."""

    def __init__(self, act: Act, refresh: Callable[[], None], mode: str = "light", error: str = "#cf222e") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._act, self._refresh = act, refresh
        self.mode, self.error = mode, error
        self.machines: Tuple[Machine, ...] = ()
        self._rows: Dict[str, Tuple[Machine, Thing]] = {}  # the key of a row of a pod or a container -> its machine and itself
        self._pending: Dict[str, str] = {}                 # the keys of the things that were asked to start or stop, and what the row says
        self.add_css_class("ogmkdev-staging")

        self.element = ExplorerTree(HEADINGS, on_toggled=self._toggled, on_selected=self._on_selected, height=HEIGHT, quiet=True)
        self.store, self.tree = self.element.store, self.element.tree

        self.buttons: Dict[str, Gtk.Button] = {}
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_margin_start(6)
        bar.set_margin_top(4)
        bar.set_margin_end(6)
        for action, label in (("start", "Start"), ("stop", "Stop"), ("refresh", "Refresh")):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _button, action=action: self._clicked(action))
            self.buttons[action] = button
            bar.append(button)
        self.info = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)  # the whole sentence is its tooltip
        self.info.set_margin_start(10)
        self.summary = Gtk.Label(xalign=1.0)
        self.summary.add_css_class("dim-label")
        bar.append(self.info)
        bar.append(self.summary)

        self.notes = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.notes.add_css_class("dim-label")
        self.notes.set_margin_start(6)
        self.notes.set_margin_bottom(4)
        self.append(bar)
        self.append(self.element)
        self.append(self.notes)
        self.element.set_vexpand(True)
        self._on_selected()

    # ------------------------------------------------------------------------------------------------- the colours

    def look(self, mode: str, error: str) -> None:
        """The colours the frame has now (the colours of the words are the ones of the folder roles in the tree, the error is the red of
        the palette). They take effect with the next ``show``."""
        self.mode, self.error = mode, error

    def _colour_of(self, thing: Thing) -> Optional[str]:
        if thing.state == "running":
            return theme.role_colour(self.mode, "test")          # the green of the tests
        if thing.state in ("paused", "degraded", "stopping", "removing"):
            return theme.role_colour(self.mode, "build")         # the amber of the build folders
        if thing.state in ("exited", "stopped") and thing.exit_code:
            return self.error
        return theme.muted_colour(self.mode)

    # ---------------------------------------------------------------------------------------------------- the rows

    def show(self, machines: Sequence[Machine], problems: Sequence[str] = (), outcomes: Sequence[Outcome] = ()) -> None:
        """Puts the machines into the tree. What the person did to the tree stays: the selected row is selected again, and the rows
        that were closed are closed again. ``problems`` are the connections of the settings that are none (they are told under the
        tree). ``outcomes`` are the actions the machines have done since: a row that was asked to start or stop stops saying so
        (a thing that did not start is as it was, and the frame says why)."""
        tree = self.tree
        selected = self.element.selected_key()
        closed = {self.store[iterator][KEY] for iterator in self._parents()
                  if not tree.row_expanded(self.store.get_path(iterator))}
        self.machines = tuple(machines)
        self._rows = {}
        for outcome in outcomes:
            self._pending.pop(key_of(outcome.machine, outcome.kind, outcome.name), None)
        self._pending = {key: word for key, word in self._pending.items()
                         if any(key == key_of(machine.name, thing.kind, thing.name) and not self._done(thing, word)
                                for machine in machines for thing in machine.things())}
        self.element.clear()
        for machine in machines:
            self._add_machine(machine)
        tree.expand_all()
        for key in closed:
            found = self.element.find(key)
            if found is not None:
                tree.collapse_row(self.store.get_path(found))
        found = self.element.find(selected) if selected else None
        if found is not None:
            self.tree.get_selection().select_iter(found)
        total = len(machines)
        reachable = sum(1 for machine in machines if machine.state == READY)
        self.summary.set_text(f"{total} machine(s), {reachable} reachable" if total else "no machines")
        refused = [outcome.text for outcome in outcomes if not outcome.ok]
        lines = [*problems, *refused]
        self.say("\n".join(lines) if lines else (
            "" if total else "No machines yet: add them in Settings > Project Settings > Staging, one NAME=URI row each."))
        self._on_selected()

    @staticmethod
    def _done(thing: Thing, word: str) -> bool:
        """Whether a start or a stop that was asked for has come to pass: the thing is up (started) or is not (stopped)."""
        return thing.up == (word == "starting…")

    def _parents(self) -> List[Gtk.TreeIter]:
        parents: List[Gtk.TreeIter] = []

        def visit(model: Gtk.TreeStore, _path: Gtk.TreePath, iterator: Gtk.TreeIter) -> bool:
            if model.iter_n_children(iterator):
                parents.append(iterator.copy())
            return False

        self.store.foreach(visit)
        return parents

    def _add_machine(self, machine: Machine) -> None:
        key = key_of(machine.name)
        top = self.element.append(None, [machine.name, key, icons.MACHINE, None, machine.summary(),
                                         self.error if machine.state == UNREACHABLE else theme.muted_colour(self.mode),
                                         False, False, False, BOLD])
        if machine.state == UNREACHABLE:
            self.element.append(top, [machine.problem or "it did not answer", key_of(machine.name, "problem"), WARNING, self.error, "",
                                      None, False, False, False, NORMAL])
            return
        if machine.pods:
            pods = self.element.append(top, self._category(machine, "pods", f"Pods ({len(machine.pods)})", icons.POD))
            for pod in machine.pods:
                row = self._thing(pods, machine, pod, icons.POD)
                for member in pod.members:
                    self._thing(row, machine, member, icons.CONTAINER)
        if machine.containers:
            category = self.element.append(top, self._category(machine, "containers", f"Containers ({len(machine.containers)})",
                                                               icons.CONTAINER))
            for container in machine.containers:
                self._thing(category, machine, container, icons.CONTAINER)

    def _category(self, machine: Machine, kind: str, label: str, icon: str) -> list:
        return [label, key_of(machine.name, kind), icon, theme.muted_colour(self.mode), "", None, False, False, False, NORMAL]

    def _thing(self, parent: Gtk.TreeIter, machine: Machine, thing: Thing, icon: str) -> Gtk.TreeIter:
        key = key_of(machine.name, thing.kind, thing.name)
        self._rows[key] = (machine, thing)
        asked = self._pending.get(key)
        clickable = (thing.can_start or thing.can_stop) and asked is None
        return self.element.append(parent, [thing.name, key, icon, None, asked or word_of(thing), self._colour_of(thing), thing.up,
                                            clickable, False, BOLD if thing.state == "running" else NORMAL])

    # ------------------------------------------------------------------------------------------------- the selection

    def selected(self) -> Optional[Tuple[Machine, Thing]]:
        """The machine and the pod or container of the selected row; None for a machine, a category or a problem."""
        return self._rows.get(self.element.selected_key())

    def select(self, machine: str, kind: str = "", name: str = "") -> bool:
        found = self.element.find(key_of(machine, kind, name))
        if found is None:
            return False
        self.element.show_row(found)
        return True

    def say(self, text: str) -> None:
        """What is wrong, under the tree: the connections that are none, and what a machine refused to do. Nothing, nothing shown."""
        self.notes.set_text(text)
        self.notes.set_visible(bool(text))

    def _on_selected(self) -> None:
        picked = self.selected()
        free = picked is not None and self.element.selected_key() not in self._pending  # a thing that was asked is not asked again
        self.buttons["start"].set_sensitive(free and picked[1].can_start)
        self.buttons["stop"].set_sensitive(free and picked[1].can_stop)
        key = self.element.selected_key()
        if picked is not None:
            text = f"{picked[0].name}: {picked[1].describe(time.time())}"
        else:
            machine = next((each for each in self.machines if key == key_of(each.name)), None)
            text = (f"{machine.name} at {machine.connection.uri}" + (f": {machine.problem}" if machine.problem else "")
                    if machine is not None else NOTHING_SELECTED)
        self.info.set_text(text)
        self.info.set_tooltip_text(text)

    # --------------------------------------------------------------------------------------------------- the actions

    def _toggled(self, iterator: Gtk.TreeIter) -> None:
        """The check mark of a row: a thing that runs is stopped, a thing that does not is started."""
        found = self._rows.get(self.store[iterator][KEY])
        if found is None or not self.store[iterator][EDITABLE]:
            return
        self.tree.get_selection().select_iter(iterator)
        self.do("stop" if found[1].up else "start", found[0], found[1])

    def do(self, action: str, machine: Machine, thing: Thing) -> None:
        """Starts or stops a thing: the row says what is going to happen until the machine has answered, and the frame is told."""
        key = key_of(machine.name, thing.kind, thing.name)
        row = self.element.find(key)
        self._pending[key] = "starting…" if action == "start" else "stopping…"
        if row is not None:
            self.store[row][ROLE] = self._pending[key]
            self.store[row][ROLE_COLOUR] = theme.role_colour(self.mode, "build")
            self.store[row][EDITABLE] = False
        self._on_selected()
        self._act(machine.name, thing.kind, thing.name, action)

    def _clicked(self, action: str) -> None:
        if action == "refresh":
            self._refresh()
            return
        picked = self.selected()
        if picked is not None and (picked[1].can_start if action == "start" else picked[1].can_stop):
            self.do(action, *picked)

    # ------------------------------------------------------------------------------------------------- what is shown

    def cells(self, machine: str, kind: str = "", name: str = "") -> Dict[str, object]:
        """What the tree shows for a row, as text: its name, the word, whether the check mark is on, whether it can be clicked."""
        found = self.element.find(key_of(machine, kind, name))
        if found is None:
            raise KeyError(key_of(machine, kind, name))
        row = self.store[found]
        return {"name": row[NAME], "word": row[ROLE], "running": row[SHOWN], "editable": row[EDITABLE], "icon": row[ICON],
                "colour": row[COLOUR], "word_colour": row[ROLE_COLOUR]}

    def keys(self) -> List[str]:
        """The keys of the rows, from the top down."""
        found: List[str] = []
        self.store.foreach(lambda model, _path, iterator: found.append(model[iterator][KEY]) or False)
        return found
