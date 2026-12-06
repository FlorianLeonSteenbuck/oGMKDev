"""The tree element of the explorer, as an element of its own: rows with an icon and a name, a word of what they are, and a check mark.

It is the tree of the project explorer (Settings > Project Settings... > File Tree), taken out of it so that other tools show their
things in the same element and in code: the explorer fills it with the folders and files of the project, the Staging tool with the
machines, pods and containers of its connections, with an icon of their own for each, because a thing that runs is no folder.

A row has ten cells (the constants below): the name, a key (the path of a folder; any text that tells the row apart for a tool that
has no paths), the icon, the colour of the name, a word (the role of a folder, the state of a container) and its colour, whether the
check mark is on, whether it can be clicked, whether the name is struck through, and the weight of the word. The element owns the
store and the tree, draws the columns, and says what the person did through three callbacks. It knows nothing of what its rows are.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

# The columns of the tree: the name, the key ("" for a row that stands for entries that are not read yet), the icon, the colour of the
# name, the word (role, state) and its colour, whether the check mark is on, whether it can be changed, whether the name is struck
# through, and the weight of the word (bold: it is a rule of its own).
NAME, PATH, ICON, COLOUR, ROLE, ROLE_COLOUR, SHOWN, EDITABLE, STRIKE, WEIGHT = range(10)
KEY = PATH  # the same cell: the path of a folder is the key of a row of the explorer
NORMAL, BOLD = 400, 700
HEIGHT = 320  # the height of the tree, in pixels
FOLDER_HEADINGS = ("Folder", "Role", "Shown")


def blank(name: str = "", key: str = "", icon: str = "") -> list:
    """The cells of a row that says nothing: no word, no check mark."""
    return [name, key, icon, None, "", None, False, False, False, NORMAL]


class ExplorerTree(Gtk.ScrolledWindow):
    """The tree. ``headings`` are the titles of its three columns (the name with its icon, the word, the check mark).

    * ``on_toggled(iterator)``: the person clicked the check mark of a row that can be clicked.
    * ``on_expanded(iterator)``: a row was opened (a folder reads its entries then).
    * ``on_selected()``: the selection changed.

    ``quiet`` leaves out the check mark of a row that cannot be clicked (the explorer shows it dimmed: the root of the project has
    one; the Staging tool shows none for a machine)."""

    def __init__(self, headings: Sequence[str] = FOLDER_HEADINGS, on_toggled: Optional[Callable[[Gtk.TreeIter], None]] = None,
                 on_expanded: Optional[Callable[[Gtk.TreeIter], None]] = None, on_selected: Optional[Callable[[], None]] = None,
                 height: int = HEIGHT, quiet: bool = False) -> None:
        super().__init__()
        self.on_toggled, self.on_expanded, self.on_selected = on_toggled, on_expanded, on_selected
        self.store = Gtk.TreeStore(str, str, str, str, str, str, bool, bool, bool, int)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_headers_visible(True)
        name_column = Gtk.TreeViewColumn(headings[0])
        name_column.set_expand(True)
        icon, name = Gtk.CellRendererPixbuf(), Gtk.CellRendererText()
        name_column.pack_start(icon, False)
        name_column.pack_start(name, True)
        name_column.add_attribute(icon, "icon-name", ICON)
        name_column.add_attribute(name, "text", NAME)
        name_column.add_attribute(name, "foreground", COLOUR)
        name_column.add_attribute(name, "strikethrough", STRIKE)
        self.tree.append_column(name_column)
        self.tree.append_column(Gtk.TreeViewColumn(headings[1], Gtk.CellRendererText(), text=ROLE, foreground=ROLE_COLOUR,
                                                   weight=WEIGHT))
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._toggled)
        attributes = {"active": SHOWN, "activatable": EDITABLE, "sensitive": EDITABLE}
        if quiet:
            attributes["visible"] = EDITABLE
        self.tree.append_column(Gtk.TreeViewColumn(headings[2], toggle, **attributes))
        self.tree.connect("row-expanded", lambda _tree, iterator, _path: self.on_expanded and self.on_expanded(iterator))
        self.tree.get_selection().connect("changed", lambda _selection: self.on_selected and self.on_selected())
        self.set_child(self.tree)
        self.set_min_content_height(height)
        self.set_has_frame(True)
        self.set_hexpand(True)

    def _toggled(self, _renderer: Gtk.CellRendererToggle, tree_path: str) -> None:
        if self.on_toggled is not None:
            self.on_toggled(self.store.get_iter(tree_path))

    # ------------------------------------------------------------ the rows

    def append(self, parent: Optional[Gtk.TreeIter], row: list) -> Gtk.TreeIter:
        """Adds a row (ten cells) below ``parent``, at the top level when it is None."""
        return self.store.append(parent, row)

    def clear(self) -> None:
        self.store.clear()

    def find(self, key: str) -> Optional[Gtk.TreeIter]:
        """The row with this key among the rows that are there (rows that were never read are not), or None."""
        found: List[Gtk.TreeIter] = []

        def visit(model: Gtk.TreeStore, _path: Gtk.TreePath, iterator: Gtk.TreeIter) -> bool:
            if model[iterator][KEY] == key:
                found.append(iterator.copy())
                return True  # stop
            return False

        self.store.foreach(visit)
        return found[0] if found else None

    def selected_row(self) -> Optional[Gtk.TreeIter]:
        _model, iterator = self.tree.get_selection().get_selected()
        return iterator

    def selected_key(self) -> str:
        """The key of the selected row, "" when no row is selected."""
        iterator = self.selected_row()
        return self.store[iterator][KEY] if iterator is not None else ""

    def show_row(self, iterator: Gtk.TreeIter) -> None:
        """Opens the rows above a row, selects it and scrolls it into view."""
        path = self.store.get_path(iterator)
        self.tree.expand_to_path(path)
        self.tree.get_selection().select_iter(iterator)
        self.tree.scroll_to_cell(path, None, True, 0.5, 0.0)

    def restyle(self, facts: Callable[[Gtk.TreeIter], Optional[list]]) -> None:
        """Gives every row the cells ``facts(row)`` makes for it (the colour, the word, its colour, the check mark, whether it can be
        clicked, the strike-through and the weight: seven cells) and leaves the rest of the row as it is. A row it answers None for
        stays as it is. The rows stay open and selected."""

        def visit(model: Gtk.TreeStore, _path: Gtk.TreePath, iterator: Gtk.TreeIter) -> bool:
            cells = facts(iterator)
            if cells is not None:
                for column, value in zip(range(COLOUR, WEIGHT + 1), cells, strict=True):
                    model[iterator][column] = value
            return False  # go on with the next row

        self.store.foreach(visit)
