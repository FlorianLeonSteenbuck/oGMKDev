"""The explorer of the project settings: the folders of the project as a tree, with what decides the role of each one.

It is the top of File Tree in the project settings (Settings > Project Settings...), so the folders of a project are managed where its
other settings are, and not in a folder manager of their own. A row is a folder or a file of the project folder, or of a folder
attached to it. The name of a folder has the colour of its role, the colour it has in the tree of the Files tool; what is not shown
(ignored, or a dot-folder) is dimmed and struck through; a folder that is hidden (still indexed, so what it declares is known) is dimmed
too, without the line. The buttons under the tree say what the selected folder is: Automatic (no rule of its own: the rule of a
folder above or the names in the settings decide), No role, one of the roles, Hidden or Ignored; the check mark of a row shows or
ignores it. The choice goes into the settings the dialog holds, as the rule of that folder or as an entry
of the ignored folders (``ogmkdev/folderconfig.py``), and the tree is coloured again at once. The .editorconfig changes when the
dialog is saved, and the tree of the Files tool follows then.

The explorer does not know the dialog. It is given three callbacks: the folders it shows, the texts of the settings the folders are
made of (``folderconfig.KEYS``), and what takes new texts for them. Its folders are read from the disk when a row is opened.

The tree itself is an element of its own (``explorer_tree.py``), which the Staging tool uses for its machines, pods and containers.
"""

from __future__ import annotations

import os
from typing import Callable, Dict, Optional, Sequence

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .. import folderconfig  # noqa: E402
from ..workspace import Workspace  # noqa: E402
from . import icons, theme  # noqa: E402
# the columns of the tree (the name, the absolute path, the icon, the colour of the name, the role in words, the colour of that,
# whether the row is shown, whether that can be changed, whether the name is struck through, the weight of the role) are the ones
# of the element; the folders have no other
from .explorer_tree import (COLOUR, EDITABLE, HEIGHT, ICON, NAME, NORMAL, BOLD, PATH, ROLE, ROLE_COLOUR, SHOWN, STRIKE,  # noqa: E402,F401
                            WEIGHT, ExplorerTree, blank)

HINTS = {
    folderconfig.AUTO: "No rule of its own: the rule of a folder above, or the names in the settings, decide",
    folderconfig.NONE: "No role, whatever its name and whatever the folders above say",
    "source": "A source folder, and everything below it",
    "test": "A test folder, and everything below it",
    "build": "A build folder, and everything below it",
    "artifacts": "A folder of artifacts, and everything below it",
    "assets": "A folder of assets, and everything below it",
    folderconfig.HIDDEN: "Not in the tree, not searched, not inspected; but indexed, so its classes and functions still resolve "
                         "and complete (vendor, include); nor is anything below it shown",
    folderconfig.IGNORED: "Not in the tree, not indexed, not searched; nor is anything below it",
}
NOTHING_SELECTED = "Select a folder or a file, then choose what it is."


class FolderExplorer(Gtk.Box):
    """The tree of the project's folders and the buttons that choose what a folder is."""

    def __init__(self, folders: Callable[[], Sequence[str]], read: Callable[[], Dict[str, str]],
                 write: Callable[[Dict[str, str]], None], mode: str = "light") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._folders, self._read, self._write = folders, read, write
        self.mode = mode
        self._syncing = False  # the buttons are being set to the selected row: that is no choice of the person
        self._labels = dict(folderconfig.role_labels())
        self.workspace = self._workspace()
        self.add_css_class("ogmkdev-explorer")

        self.element = ExplorerTree(on_toggled=self._shown_toggled, on_expanded=self._read_children, on_selected=self._on_selected)
        self.store, self.tree = self.element.store, self.element.tree

        # one button for every choice, in one group: the chosen one is down. A button of the group that is not on show stands for
        # "no choice" (nothing is selected), because a group cannot be switched off.
        self.buttons: Dict[str, Gtk.ToggleButton] = {}
        strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        strip.add_css_class("linked")
        strip.add_css_class("ogmkdev-roles")
        self._no_choice = Gtk.ToggleButton()
        for choice, label in folderconfig.role_labels():
            button = Gtk.ToggleButton(label=label)
            button.add_css_class(f"role-{choice}")
            button.set_tooltip_text(HINTS[choice])
            button.set_group(self._no_choice)
            button.connect("toggled", self._on_button, choice)
            strip.append(button)
            self.buttons[choice] = button

        self.info = Gtk.Label(xalign=0, wrap=True)
        self.notes = Gtk.Label(xalign=0, wrap=True)
        self.notes.add_css_class("dim-label")
        self.append(self.element)
        self.append(strip)
        self.append(self.info)
        self.append(self.notes)
        self.reload()

    # ------------------------------------------------------------ the rows

    def _workspace(self) -> Workspace:
        return Workspace.from_properties(list(self._folders()), self._read())

    @staticmethod
    def _entries(folder: str) -> list:
        """The entries of a folder as the tree lists them: folders first, the names that start with a dot last, then by name."""
        try:
            return sorted(os.scandir(folder), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.startswith("."),
                                                             e.name.lower()))
        except OSError:
            return []

    def _facts(self, path: str, is_dir: bool, root: bool) -> list:
        """The cells of a row after its icon: the colour of the name, the role, the colour of the role, shown, editable, struck through,
        weight."""
        if root:
            return [None, "", None, True, False, False, NORMAL]
        workspace = self.workspace
        ignored = bool(workspace.excluded_by(path))
        dot = not ignored and workspace.is_dot_hidden(path)
        hidden = not ignored and not dot and workspace.is_concealed(path)  # not shown, but indexed
        role, _reason = workspace.decide(path)
        has_rule = is_dir and folderconfig.choice_of(workspace, path) not in (folderconfig.AUTO, folderconfig.HIDDEN,
                                                                              folderconfig.IGNORED)
        muted = theme.muted_colour(self.mode)
        if ignored:
            label, name_colour = "Ignored", muted
        elif dot:
            label, name_colour = "Dot-folder" if is_dir else "Dot-file", muted
        elif hidden:
            label, name_colour = "Hidden, indexed", muted
        elif role:
            label, name_colour = self._labels[role], theme.role_colour(self.mode, role)
        else:
            label, name_colour = ("No role" if has_rule else ""), None
        return [name_colour, label, name_colour if label else None, not (ignored or dot or hidden),
                not workspace.is_dot_hidden(path), ignored or dot, BOLD if has_rule else NORMAL]

    def _row(self, name: str, path: str, is_dir: bool, root: bool = False) -> list:
        return [name, path, icons.FOLDER if is_dir else icons.FILE, *self._facts(path, is_dir, root)]

    def _fill(self, parent: Optional[Gtk.TreeIter], folder: str) -> None:
        for entry in self._entries(folder):
            is_dir = entry.is_dir(follow_symlinks=False)
            node = self.store.append(parent, self._row(entry.name, entry.path, is_dir))
            if is_dir:
                self.store.append(node, blank())  # read when it is opened

    def _read_children(self, node: Gtk.TreeIter) -> None:
        """Replaces the row that stands for the entries of a folder by the entries. The entries are put in first: a row that has no
        row below it for a moment is shut by the tree, and the folder would not stay open."""
        if self.store.iter_n_children(node) == 1:
            first = self.store.iter_nth_child(node, 0)
            if self.store[first][PATH] == "":
                self._fill(node, self.store[node][PATH])
                self.store.remove(first)

    def reload(self) -> None:
        """Builds the tree again from the folders and the settings: when the attached folders change."""
        self.workspace = self._workspace()
        self.store.clear()
        for folder in self._folders():
            if not os.path.isdir(folder):
                continue
            node = self.store.append(None, self._row(os.path.basename(folder) or folder, folder, True, root=True))
            self._fill(node, folder)
            self.tree.expand_row(self.store.get_path(node), False)
        self.notes.set_text("")
        self._sync_controls()

    def refresh(self) -> None:
        """Reads the settings again: every row that is loaded gets its colour, role and marks anew; the rows stay open and selected."""
        self.workspace = self._workspace()

        def facts(iterator: Gtk.TreeIter) -> Optional[list]:
            path = self.store[iterator][PATH]
            if not path:
                return None
            return self._facts(path, self.store[iterator][ICON] == icons.FOLDER, root=self.store.iter_parent(iterator) is None)

        self.element.restyle(facts)
        self._sync_controls()

    # ------------------------------------------------------------ the selection

    def selected_path(self) -> str:
        """The path of the selected row, "" when no row is selected."""
        return self.element.selected_key()

    def row_of(self, path: str) -> Optional[Gtk.TreeIter]:
        """The row of a path that is loaded (a folder that was never opened has none of its entries), or None."""
        return self.element.find(path)

    def select(self, path: str) -> bool:
        """Selects the row of ``path``: the folders above it are opened. Returns whether the explorer has such a row."""
        path = os.path.abspath(path)
        for index in range(self.store.iter_n_children(None)):
            node = self.store.iter_nth_child(None, index)
            root = self.store[node][PATH]
            if path != root and not path.startswith(root + os.sep):
                continue
            for part in os.path.relpath(path, root).split(os.sep):
                if part in ("", "."):
                    continue
                self._read_children(node)
                child = self.store.iter_children(node)
                while child is not None and self.store[child][NAME] != part:
                    child = self.store.iter_next(child)
                if child is None:
                    return False
                node = child
            self.element.show_row(node)
            return True
        return False

    def _on_selected(self) -> None:
        self.notes.set_text("")  # what a change said is about the row it was made on
        self._sync_controls()

    def _editable(self, path: str) -> bool:
        located = self.workspace.folder_of(path)
        return located is not None and located[1] not in ("", ".") and not self.workspace.is_dot_hidden(path)

    def _sync_controls(self) -> None:
        """The buttons and the line under them follow the selected row: the choice it has is down, a choice it cannot take is dimmed."""
        path = self.selected_path()
        self._syncing = True
        try:
            if not path:
                self._no_choice.set_active(True)
                for button in self.buttons.values():
                    button.set_sensitive(False)
                self.info.set_text(NOTHING_SELECTED)
                return
            editable, is_dir = self._editable(path), os.path.isdir(path)
            for choice, button in self.buttons.items():
                button.set_sensitive(editable and (is_dir or choice in (folderconfig.AUTO, folderconfig.IGNORED)))
            self.buttons[folderconfig.choice_of(self.workspace, path)].set_active(True)
            self.info.set_text(folderconfig.describe(self.workspace, path))
        finally:
            self._syncing = False

    # ------------------------------------------------------------ the choices

    def _on_button(self, button: Gtk.ToggleButton, choice: str) -> None:
        if not self._syncing and button.get_active() and self.selected_path():
            self.choose(choice)

    def choose(self, choice: str) -> folderconfig.Change:
        """What a button does: the selected row becomes ``choice``. The change goes to the settings, the tree is coloured again, and
        the notes under the buttons say what else the change did."""
        path = self.selected_path()
        change = folderconfig.apply_choice(self.workspace, self._read(), path, choice) if path else folderconfig.Change({}, ())
        self._apply(change)
        return change

    def _on_shown_toggled(self, _renderer: Optional[Gtk.CellRendererToggle], tree_path: str) -> None:
        self._shown_toggled(self.store.get_iter(tree_path))

    def _shown_toggled(self, iterator: Gtk.TreeIter) -> None:
        """A click on the check mark of a row: the row is selected, and shown or ignored."""
        if self.store[iterator][PATH]:
            self.tree.get_selection().select_iter(iterator)
            self.toggle_shown(self.store[iterator][PATH])

    def toggle_shown(self, path: str) -> folderconfig.Change:
        """The check mark of a row: a shown row is ignored, one that is ignored or hidden is shown. The role the row has stays."""
        shown = not self.workspace.is_hidden(path)
        change = folderconfig.apply_visibility(self.workspace, self._read(), path, not shown)
        self._apply(change)
        return change

    def _apply(self, change: folderconfig.Change) -> None:
        if change.values:
            self._write(change.values)
        self.refresh()
        self.notes.set_text("\n".join(change.notes))
