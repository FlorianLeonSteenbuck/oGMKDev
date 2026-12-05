"""The Files tree as a place to make things, and a tree that follows the disk.

New files and folders are made from the File menu and from the right-click menu of the tree (``New File...``, ``New Folder...``,
``Copy Path``). A file name may name folders below the one the file goes into (``src/Cart.php``): they are made. The file is made
from the file template of its extension (``ogmkdev/filetemplates.py``) or is empty, and is opened.

Whatever is made, or saved as a new file, or changed by another program, shows in the tree: ``sync_tree`` reads one folder again and
changes only the rows that differ, so an open folder stays open.
"""

from __future__ import annotations

import os
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import filetemplates  # noqa: E402
from ..settings import SettingsStore  # noqa: E402
from . import icons  # noqa: E402

HIDDEN_NAMES = {".git", "node_modules", "__pycache__"}  # never shown in the tree


class FilesMixin:
    """Window methods; uses ``tree``, ``tree_store``, ``workspace``, ``folder``, ``area``, ``manage``, ``context_model``,
    ``ask_text``, ``open_file``, ``copy_text``, ``set_status`` and ``_role_colour``."""

    _tree_target: str = ""  # the path of the row the right-click menu of the tree was opened on

    # ------------------------------------------------------------------------------------------------ the menu of the tree

    def _install_tree_menu(self) -> None:
        """The right-click menu of the Files tree: a popover on the scrolled window that holds the tree (a tree view has the buttons
        of its columns as children, and GTK does not place a popover among them). What it shows is asked for when it opens."""
        self._tree_popover = Gtk.PopoverMenu.new_from_model(Gio.Menu())
        self._tree_popover.set_parent(self.files_page)
        self._tree_popover.set_has_arrow(False)
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", self._on_tree_pressed)
        self.tree.add_controller(click)

    def _on_tree_pressed(self, _gesture, _n_press, x, y) -> None:
        bin_x, bin_y = self.tree.convert_widget_to_bin_window_coords(int(x), int(y))
        hit = self.tree.get_path_at_pos(bin_x, bin_y)
        self._tree_target = ""
        if hit is not None:
            self.tree.get_selection().select_path(hit[0])
            self._tree_target = self.tree_store[self.tree_store.get_iter(hit[0])][1]
        self._tree_popover.set_menu_model(self.context_model("tree"))
        point = self.tree.translate_coordinates(self.files_page, x, y) or (x, y)  # the popover is a child of the scrolled window
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(point[0]), int(point[1]), 1, 1
        self._tree_popover.set_pointing_to(rect)
        self._tree_popover.popup()

    def selected_tree_path(self) -> str:
        """The path of the row of the tree that is selected, "" for none (or for a row that is no path)."""
        _model, iterator = self.tree.get_selection().get_selected()
        return self.tree_store[iterator][1] if iterator is not None else ""

    # ------------------------------------------------------------------------------------------------------ making things

    def folder_for_new(self) -> str:
        """The folder that a new file or folder goes into: the folder of the row the menu was opened on (or that is selected),
        the folder of a file row, else the folder of the open file, else the project folder."""
        target = self._tree_target or self.selected_tree_path()
        if target and os.path.isdir(target):
            return target
        if target and os.path.isfile(target):
            return os.path.dirname(target)
        current = self.area.current_path()
        if current and os.path.isabs(current):
            return os.path.dirname(current)
        return self.folder

    def _shown(self, folder: str) -> str:
        """A folder as the dialogs name it: below its project folder when it is in one."""
        for root in self.project_folders:
            if folder == root:
                return os.path.basename(root) or root
            if folder.startswith(root + os.sep):
                return os.path.relpath(folder, root)
        return folder

    def new_file(self) -> None:
        """New File...: asks for a name, makes the file from the file template of its extension (empty without one), shows it in
        the tree and opens it. The name may name folders (``src/Cart.php``)."""
        folder = self.folder_for_new()
        self._tree_target = ""
        self.ask_text("New file", f"Name in {self._shown(folder)} (for example Cart.php or src/Cart.php):",
                      lambda name: self.create_file_named(folder, name))

    def create_file_named(self, folder: str, name: str) -> Optional[str]:
        """Makes the file ``name`` below ``folder`` (see ``new_file``); its path, None when it was not made (the status line says
        why)."""
        properties = SettingsStore(self.folder).effective_for(os.path.join(folder, name.strip() or "_"))
        try:
            created = filetemplates.create_new_file(folder, name, self.folder, properties)
        except ValueError as problem:
            self.set_status(str(problem))
            return None
        self.sync_tree(os.path.dirname(created.path))
        self.open_file(created.path, created.line, created.column)
        self.set_status(created.message)
        return created.path

    def new_folder(self) -> None:
        """New Folder...: asks for a name (it may name folders below it), makes the folder and shows it in the tree."""
        folder = self.folder_for_new()
        self._tree_target = ""
        self.ask_text("New folder", f"Name in {self._shown(folder)}:", lambda name: self.create_folder_named(folder, name))

    def create_folder_named(self, folder: str, name: str) -> Optional[str]:
        """Makes the folder ``name`` below ``folder``; its path, None when it was not made (the status line says why)."""
        name = name.strip()
        parts = name.split("/")
        if not name or "\\" in name or any(part in ("", ".", "..") for part in parts):
            self.set_status("the folder name is a path below the folder: no .., no empty parts, no leading or trailing /")
            return None
        path = os.path.join(folder, *parts)
        if os.path.exists(path):
            self.set_status(f"not created, {name} exists already")
            return None
        try:
            os.makedirs(path)
        except OSError as problem:
            self.set_status(f"not created, {name} cannot be made: {problem.strerror}")
            return None
        self.sync_tree(os.path.dirname(path))
        self.reveal_in_tree(path)
        self.set_status(f"created the folder {path}")
        return path

    def copy_tree_path(self) -> None:
        """Copy Path: the path of the row the menu was opened on (or that is selected) onto the clipboard."""
        target = self._tree_target or self.selected_tree_path()
        self._tree_target = ""
        if target:
            self.copy_text(target)
        else:
            self.set_status("no row to copy the path of")

    # ------------------------------------------------------------------------------------------------- the tree and the disk

    def _is_unloaded(self, node) -> bool:
        """Whether a folder row of the tree has not been opened yet: it holds the one placeholder row, and is read when it opens."""
        store = self.tree_store
        return store.iter_n_children(node) == 1 and store[store.iter_nth_child(node, 0)][1] == ""

    def _loaded_iter(self, path: str):
        """The row of a folder or file that the tree has loaded, None when it has not (a folder that was not opened, a hidden
        one, or a path outside the folders of the project)."""
        store = self.tree_store
        for index in range(store.iter_n_children(None)):
            root = store.iter_nth_child(None, index)
            root_path = store[root][1]
            if not root_path or (path != root_path and not path.startswith(root_path + os.sep)):
                continue
            node = root
            for part in os.path.relpath(path, root_path).split(os.sep):
                if part in ("", "."):
                    continue
                if self._is_unloaded(node):
                    return None
                child = store.iter_children(node)
                while child is not None and store[child][0] != part:
                    child = store.iter_next(child)
                if child is None:
                    return None
                node = child
            return node
        return None

    def sync_tree(self, folder: str) -> None:
        """The rows of a folder of the tree follow the disk: entries that are new appear (in their place, folders first), entries that
        are gone leave, and the rest stays as it is, so a folder that is open stays open. A folder the tree has not opened yet is
        left alone: it is read when it opens. For a folder that is new itself (made with its parents) the nearest folder above it
        that the tree has is read, and shows the first new folder."""
        node = self._loaded_iter(folder)
        while node is None and os.path.dirname(folder) != folder:
            folder = os.path.dirname(folder)
            node = self._loaded_iter(folder)
        if node is None or self._is_unloaded(node):
            return
        store = self.tree_store
        try:
            with os.scandir(folder) as scan:
                entries = sorted(scan, key=lambda entry: (not entry.is_dir(), entry.name.lower()))
        except OSError:
            entries = []
        shown = [entry for entry in entries if entry.name not in HIDDEN_NAMES and not self.workspace.is_hidden(entry.path)]
        wanted = {entry.path for entry in shown}
        present = set()
        child = store.iter_children(node)
        while child is not None:
            following = store.iter_next(child)
            if store[child][1] in wanted:
                present.add(store[child][1])
            else:
                store.remove(child)
            child = following
        for position, entry in enumerate(shown):
            if entry.path in present:
                continue
            is_dir = entry.is_dir(follow_symlinks=False)
            row = store.insert(node, position, [entry.name, entry.path, icons.FOLDER if is_dir else icons.FILE,
                                                self._role_colour(entry.path) if is_dir else None])
            if is_dir:
                store.append(row, ["", "", "", None])  # filled when the folder is opened

    def _on_disk_changed(self, path: str) -> bool:
        """Something was created, deleted or moved in a folder of the project (a program, or the frame): the tree reads it again."""
        self._tree_sync_sources.discard(path)
        self.sync_tree(path)
        return False

    def follow_disk(self, file: Gio.File, event: Gio.FileMonitorEvent) -> None:
        """What the folder monitors tell: a change in the entries of a folder reads that folder again, a moment later (many events
        come at once when a program writes many files)."""
        if event not in (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.MOVED_IN,
                         Gio.FileMonitorEvent.MOVED_OUT, Gio.FileMonitorEvent.RENAMED):
            return
        target = file.get_path()
        if not target:
            return
        folder = os.path.dirname(target)
        sources = self.__dict__.setdefault("_tree_sync_sources", set())
        if folder not in sources:
            sources.add(folder)
            GLib.timeout_add(150, self._on_disk_changed, folder)
