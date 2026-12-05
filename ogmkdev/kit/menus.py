"""Menus: the menu bar and the context menus as a tree that every part of the program can add to.

An ``Item`` is one entry: a label, the name of its action, what the action runs (``target``), an accelerator, and an
optional ``when`` that decides, for the context it is asked about, whether the entry is there. A ``Menu`` holds items,
separators and submenus (a menu inside a menu is a ``Menu`` too). ``MenuBar`` is the menus of the window under their titles;
``Contexts`` holds the context menus by name.

An extension adds an entry with one call, at a place it names::

    bar.add("Tools/Navigate", "Show Metrics", "show-metrics", target="show_metrics", after="show-structure")

A context menu is not only a fixed list: ``Contexts.build`` asks the things under the pointer for the entries they bring
along (a type that has a ``context_menu`` method gives its own), puts them first, and adds the entries of the named menu
whose ``when`` fits. Nothing is listened to: the menu is built when it is wanted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

from . import Failure, failed

Target = Union[str, Callable[[], Any]]  # the name of what runs, or a function that runs it


@dataclass(frozen=True)
class Item:
    """One entry of a menu."""

    label: str
    action: str
    target: Target = ""
    accelerator: str = ""
    icon: str = ""
    when: Optional[Callable[[Any], bool]] = None  # asked with the context; the entry is there when it answers True

    def visible(self, context: Any = None) -> bool:
        return self.when is None or bool(self.when(context))

    def as_tuple(self) -> Tuple[str, str, str, Target]:
        """The entry as the tables of the window had it: (label, action, accelerator, target)."""
        return (self.label, self.action, self.accelerator, self.target)


class Separator:
    """A line between two sections of a menu."""

    def __repr__(self) -> str:
        return "SEPARATOR"


SEPARATOR = Separator()
Entry = Union[Item, "Menu", Separator]


class Menu:
    """A menu or a submenu: items, separators and submenus in an order."""

    def __init__(self, label: str = "", entries: Iterable[Entry] = ()) -> None:
        self.label = label
        self.entries: List[Entry] = list(entries)

    # ---------------------------------------------------------------------------------------------- adding

    def add(self, label: str, action: str, target: Target = "", accelerator: str = "", *, icon: str = "",
            when: Optional[Callable[[Any], bool]] = None, before: str = "", after: str = "") -> Item:
        """Adds an entry at the end, or before or after the entry (an action name) or submenu (its label) named."""
        item = Item(label, action, target, accelerator, icon, when)
        self._put(item, before, after)
        return item

    def separator(self, *, before: str = "", after: str = "") -> None:
        self._put(SEPARATOR, before, after)

    def group(self, label: str, *, before: str = "", after: str = "") -> "Menu":
        """The submenu of that label; it is made (at the end, or where ``before`` or ``after`` says) when it is not there."""
        for entry in self.entries:
            if isinstance(entry, Menu) and entry.label == label:
                return entry
        menu = Menu(label)
        self._put(menu, before, after)
        return menu

    def _put(self, entry: Entry, before: str, after: str) -> None:
        anchor, shift = (before, 0) if before else (after, 1)
        if anchor:
            for index, other in enumerate(self.entries):
                if self._is(other, anchor):
                    self.entries.insert(index + shift, entry)
                    return
        self.entries.append(entry)

    @staticmethod
    def _is(entry: Entry, name: str) -> bool:
        return (isinstance(entry, Item) and entry.action == name) or (isinstance(entry, Menu) and entry.label == name)

    # ---------------------------------------------------------------------------------------------- finding

    def find(self, path: str) -> Union["Menu", Item, None]:
        """The submenu at a path such as ``"Tools/Navigate"``, or the entry at ``"Tools/Navigate/show-structure"`` (its
        action name or its label); None when there is none."""
        node: Union[Menu, Item, None] = self
        for part in [part for part in path.split("/") if part]:
            if not isinstance(node, Menu):
                return None
            found: Union[Menu, Item, None] = None
            for entry in node.entries:
                if isinstance(entry, Menu) and entry.label == part:
                    found = entry
                    break
                if isinstance(entry, Item) and part in (entry.action, entry.label):
                    found = entry
                    break
            node = found
            if node is None:
                return None
        return node

    def at(self, path: str) -> "Menu":
        """The submenu at a path, made (with the menus above it) when it is not there. A path that names an entry is an
        error: ValueError."""
        node = self
        for part in [part for part in path.split("/") if part]:
            node = node.group(part)
        return node

    def remove(self, action: str) -> bool:
        """Takes the entry with this action name out, in this menu or below it; whether there was one."""
        for index, entry in enumerate(self.entries):
            if isinstance(entry, Item) and entry.action == action:
                del self.entries[index]
                return True
            if isinstance(entry, Menu) and entry.remove(action):
                return True
        return False

    def walk(self, path: Tuple[str, ...] = ()) -> Iterator[Tuple[Tuple[str, ...], Item]]:
        """Every item of the menu and its submenus, as (the labels of the menus it is in, the item)."""
        for entry in self.entries:
            if isinstance(entry, Menu):
                yield from entry.walk(path + (entry.label,))
            elif isinstance(entry, Item):
                yield path, entry

    def actions(self) -> List[str]:
        return [item.action for _path, item in self.walk()]

    # ------------------------------------------------------------------------------------------- reading it

    def shown(self, context: Any = None) -> List[Entry]:
        """The entries that are there for a context: the entries whose ``when`` says no are left out, a submenu with
        nothing left is left out, and the separators are tidied (none first or last, none twice)."""
        result: List[Entry] = []
        for entry in self.entries:
            if isinstance(entry, Item):
                if entry.visible(context):
                    result.append(entry)
            elif isinstance(entry, Menu):
                inner = entry.shown(context)
                if inner:
                    result.append(Menu(entry.label, inner))
            else:
                result.append(entry)
        return tidy(result)

    def describe(self, indent: int = 0) -> List[str]:
        """The menu as lines of text, for the overview."""
        lines: List[str] = []
        pad = "  " * indent
        for entry in self.entries:
            if isinstance(entry, Menu):
                lines.append(f"{pad}{entry.label} >")
                lines += entry.describe(indent + 1)
            elif isinstance(entry, Item):
                lines.append(f"{pad}{entry.label}  [{entry.action}]" + (f"  {entry.accelerator}" if entry.accelerator else ""))
            else:
                lines.append(f"{pad}---")
        return lines


def tidy(entries: Sequence[Entry]) -> List[Entry]:
    """Separators first or last are dropped, and one that follows another."""
    result: List[Entry] = []
    for entry in entries:
        if isinstance(entry, Separator) and (not result or isinstance(result[-1], Separator)):
            continue
        result.append(entry)
    while result and isinstance(result[-1], Separator):
        result.pop()
    return result


class MenuBar(Menu):
    """The menus of a window under their titles: the submenus of the bar are its menus."""

    def menu(self, title: str) -> Menu:
        return self.group(title)

    def titles(self) -> List[str]:
        return [entry.label for entry in self.entries if isinstance(entry, Menu)]

    def extend(self, path: str, label: str, action: str, target: Target = "", accelerator: str = "", **place: Any) -> Item:
        """Adds an entry to the menu at the path (``"Tools/Navigate"``), which is made if it is not there."""
        return self.at(path).add(label, action, target, accelerator, **place)

    def duplicates(self) -> List[str]:
        """Action names that more than one entry has: an action runs one thing, so each name belongs to one entry."""
        seen: Dict[str, int] = {}
        for _path, item in self.walk():
            seen[item.action] = seen.get(item.action, 0) + 1
        return sorted(name for name, count in seen.items() if count > 1)


def contributions(subject: Any) -> List[Item]:
    """The entries a thing brings to a context menu: what its ``context_menu()`` gives, items or (label, action[, target])
    tuples. A thing without the method, or a result of another shape, gives none."""
    method = getattr(subject, "context_menu", None)
    if not callable(method):
        return []
    try:
        found = method()
    except Exception:  # a thing that fails to give its entries does not break the menu
        return []
    items: List[Item] = []
    for entry in found or ():
        if isinstance(entry, Item):
            items.append(entry)
        elif isinstance(entry, (tuple, list)) and 2 <= len(entry) <= 4 and all(isinstance(part, str) for part in entry[:2]):
            items.append(Item(*entry))
    return items


class Contexts:
    """The context menus by name (``editor``, ``tree``, ...), and the way to build the menu for what is under the pointer."""

    def __init__(self) -> None:
        self._menus: Dict[str, Menu] = {}

    def menu(self, name: str) -> Menu:
        """The context menu of that name, made when it is not there."""
        if name not in self._menus:
            self._menus[name] = Menu(name)
        return self._menus[name]

    def names(self) -> List[str]:
        return list(self._menus)

    def build(self, name: str, subjects: Iterable[Any] = (), context: Any = None) -> List[Entry]:
        """The entries for the pointer: first what the things under it bring (the most specific), a separator, then the
        entries of the named menu that fit the context (the context is the subjects when none is given). An action name
        that is there twice stays once, at its first place."""
        things = list(subjects)
        asked = things if context is None else context
        brought: List[Entry] = []
        for subject in things:
            brought += contributions(subject)
        fixed = self._menus[name].shown(asked) if name in self._menus else []
        combined = tidy(brought + ([SEPARATOR] if brought and fixed else []) + fixed)
        seen: set = set()
        result: List[Entry] = []
        for entry in combined:
            if isinstance(entry, Item):
                if entry.action in seen:
                    continue
                seen.add(entry.action)
            result.append(entry)
        return tidy(result)
