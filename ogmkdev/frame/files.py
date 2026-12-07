"""The Files tree as a place to make things and to change them, and a tree that follows the disk.

New files and folders are made from the File menu and from the right-click menu of the tree (``New File...``, ``New Folder...``,
``Copy Path``). A file name may name folders below the one the file goes into (``src/Cart.php``): they are made. The file is made
from the file template of its extension (``ogmkdev/filetemplates.py``) or is empty, and is opened.

A file or a folder is renamed (``Rename...``, F2) or moved into another folder (``Move...``) from the File menu and from the
right-click menu of the tree. The disk is changed by ``ogmkdev/fileops.py``, which refuses what would overwrite or lose something;
everything that knows the old path follows: the editors that show the file (also with text that is not saved), their tabs, the local
history, the Files tree, the index.

Whatever is made, or saved as a new file, or changed by another program, shows in the tree: ``sync_tree`` reads one folder again and
changes only the rows that differ, so an open folder stays open.
"""

from __future__ import annotations

import os
from typing import Optional, Tuple

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import fileops, filetemplates, folderconfig  # noqa: E402
from ..settings import SettingsStore  # noqa: E402
from ..workspace import Workspace  # noqa: E402
from . import icons  # noqa: E402

HIDDEN_NAMES = {".git", "node_modules", "__pycache__"}  # never shown in the tree


class FilesMixin:
    """Window methods; uses ``tree``, ``tree_store``, ``workspace``, ``folder``, ``project_folders``, ``area``, ``editors``, ``manage``,
    ``local_history``, ``context_model``, ``ask_text``, ``open_file``, ``copy_text``, ``set_status``, ``_role_colour`` and
    ``_open_frames``."""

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

    # ------------------------------------------------------------------------------------------------------ rename and move

    def entry_to_change(self) -> str:
        """The file or folder that Rename and Move are for: the row the right-click menu of the tree was opened on; else the selected
        row, while the tree has the focus; else the file of the active tab; else the selected row. "" when there is none."""
        target = self._tree_target
        if not target and self.tree.is_focus():
            target = self.selected_tree_path()
        return target or self.area.current_path() or self.selected_tree_path()

    def _cannot_change(self, path: str) -> Optional[str]:
        """Why the file or folder ``path`` cannot be renamed or moved, None when it can: a project folder of a window, or a folder that
        holds one, is what that window stands on."""
        if not os.path.lexists(path):
            return f"{os.path.basename(path)} is not there any more"
        for frame in self._open_frames():
            for root in frame.project_folders:
                if fileops.is_below(root, path):
                    if root == path:
                        return f"{os.path.basename(root) or root} is a project folder: it cannot be renamed or moved while it is open"
                    return f"the project folder {root} is inside it: it cannot be renamed or moved while that is open"
        return None

    def rename_path(self) -> None:
        """Rename...: asks for the new name of the file or folder (see ``entry_to_change``) and gives it that name, where it is. The
        editors that show the file, or files below the folder, follow, with the text that is not saved."""
        path = self.entry_to_change()
        self._tree_target = ""
        if not path:
            self.set_status("no file or folder to rename")
            return
        reason = self._cannot_change(path)
        if reason:
            self.set_status(reason)
            return
        folder, current = os.path.split(path)
        self.manage.dialogs.text("Rename", f"New name for {current}:", lambda name: self.rename_to(path, name), default=current,
                                 validate=lambda text: fileops.check_name(folder, text, current))

    def rename_to(self, path: str, name: str) -> Optional[str]:
        """Gives ``path`` the name ``name`` (see ``rename_path``); the new path, None when it was not renamed (the status line says why)."""
        reason = self._cannot_change(path)
        if reason:
            self.set_status(reason)
            return None
        try:
            renamed = fileops.rename(path, name)
        except ValueError as problem:
            self.set_status(str(problem))
            return None
        self._followed(path, renamed, "renamed")
        return renamed

    def move_path(self) -> None:
        """Move...: asks for the folder that the file or folder (see ``entry_to_change``) goes into, and moves it there under the same
        name. The editors that show the file, or files below the folder, follow, with the text that is not saved."""
        path = self.entry_to_change()
        self._tree_target = ""
        if not path:
            self.set_status("no file or folder to move")
            return
        reason = self._cannot_change(path)
        if reason:
            self.set_status(reason)
            return
        self.manage.dialogs.folder(f"Move {os.path.basename(path)} to", lambda folder: self.move_to(path, folder), accept="Move",
                                   start=os.path.dirname(path))

    def move_to(self, path: str, folder: str) -> Optional[str]:
        """Moves ``path`` into ``folder`` (see ``move_path``); the new path, None when it was not moved (the status line says why)."""
        reason = self._cannot_change(path)
        if reason:
            self.set_status(reason)
            return None
        try:
            moved = fileops.move(path, folder)
        except ValueError as problem:
            self.set_status(str(problem))
            return None
        self._followed(path, moved, "moved")
        return moved

    def _followed(self, old: str, new: str, verb: str) -> None:
        """What follows a file or folder that was renamed or moved on the disk, from ``old`` to ``new``: the folder marks that name it by
        its path, the local history of the files, the editors that show them (a buffer keeps its text, also what is not saved, its
        undo history and its marks) and then, in every window, the tabs, the Files tree (a folder that was open stays open, and the
        entry is selected) and the index."""
        is_folder = os.path.isdir(new)
        before = self.workspace
        open_folders = {id(frame): frame._expanded_folders(old) if is_folder else [] for frame in self._open_frames()}
        marks_moved, marks_stayed = self._follow_marks(old, new)
        self.local_history.relocate(old, new)
        followed = self.editors.rename(old, new) if any(
            path and fileops.is_below(path, old) for frame in self._open_frames() for path in frame.area.pages.values()) else 0
        for frame in self._open_frames():  # the other windows show the same files and folders, and the same buffers
            same_marks = marks_moved and frame.folder == self.folder  # a window of this project reads the marks that were written
            if same_marks and frame is not self:
                frame.workspace = Workspace.from_properties(
                    frame.project_folders, SettingsStore(frame.folder).effective_for(os.path.join(frame.folder, "_")))
            frame._follow_here(old, new, open_folders[id(frame)], is_folder or same_marks, verb, same_marks)
        self.set_status(f"{verb} {self._shown(old)} to {self._shown(new)}" + marks_stayed + self._mark_notes(before, old, new)
                        + ("" if followed is not None else " (the open editors could not follow: close and open them again)"))

    def _follow_here(self, old: str, new: str, open_folders: list, reindex: bool, verb: str, marks_moved: bool) -> None:
        """The part of a rename or a move that each window does for itself: its tabs say the new names, its Files tree shows the new place
        (the folders in ``open_folders`` were open, and are again), its state of the saves and its history are those of the new paths, and
        its index is read again (``reindex``: a folder, or marks that changed, so more than one file)."""
        self._follow_path_state(old, new)
        for page, path in [(page, path) for page, path in self.area.pages.items() if path and fileops.is_below(path, old)]:
            self.area.rename(page, fileops.relocate(path, old, new))
        for folder in {os.path.dirname(old), os.path.dirname(new)}:
            self.sync_tree(folder)
        revealed = self.reveal_in_tree(new)  # the rows between the entry and the roots are read, if the tree had not
        for folder in open_folders:  # the outermost first: opening a folder loads the rows of the ones below
            node = self._loaded_iter(fileops.relocate(folder, old, new))
            if node is not None:
                self._fill_if_placeholder(node)
                self.tree.expand_row(self.tree_store.get_path(node), False)
        if revealed and os.path.isdir(new) and old not in open_folders:
            self.tree.collapse_row(self.tree_store.get_path(self._loaded_iter(new)))  # revealing opens the folder: it was closed
        self._sync_loose()
        if marks_moved:
            self._refresh_role_colours()
        self._follow_index(old, new, reindex, verb)

    def _follow_marks(self, old: str, new: str) -> Tuple[bool, str]:
        """The marks of the folders of the project (roles, rules, ignored and hidden folders) that name the entry by its path name its new
        path from now on, and the workspace is read again. Whether any setting changed, and for the status line what stayed behind."""
        was, now = self.workspace.folder_of(old), self.workspace.folder_of(new)
        if was is None or now is None or was[1] in ("", ".") or now[1] in ("", "."):
            return False, ""
        if any(os.path.exists(os.path.join(root, was[1])) for root in self.workspace.folders if root != was[0]):
            return False, ""  # the marks name the path below every project folder: another folder has the old path too, and keeps them
        store = SettingsStore(self.folder)
        props = store.read("project")
        stayed = ("; the marks of " + was[1] + " stay behind: at the top level a mark would name every folder of that name"
                  if folderconfig.left_behind(props, was[1], now[1]) else "")
        changed = folderconfig.following(props, was[1], now[1])
        if not changed:
            return False, stayed
        store.apply("project", changed)
        self.workspace = Workspace.from_properties(self.project_folders, store.effective_for(os.path.join(self.folder, "_")))
        return True, stayed

    def _mark_notes(self, before: Workspace, old: str, new: str) -> str:
        """For the status line: what the folder marks do differently at the new place. A name or a pattern that ignored or hid the entry
        where it was and does not at its new place (a name names every folder of that name, so it does not follow the entry; a path
        does, see ``_follow_marks``), and an entry that is not shown in the tree there any more."""
        now = self.workspace
        if now.folder_of(new) is None:
            return ""  # outside the project there are no marks
        notes = []
        lost = (set(before.excluded_by(old)) | set(before.hidden_by(old))) - (set(now.excluded_by(new)) | set(now.hidden_by(new)))
        if lost:
            notes.append(f"'{', '.join(sorted(lost))}' no longer applies to it")
        if now.is_hidden(new) and not before.is_hidden(old):
            notes.append("it is not shown in the tree there (ignored or hidden)")
        return "; " + "; ".join(notes) if notes else ""

    def _follow_index(self, old: str, new: str, is_folder: bool, verb: str) -> None:
        """The index knows the definitions at the new place: a file is read again at once (as after a save), the files of a folder in the
        background (the cache keeps that quick)."""
        index = getattr(self, "index", None)
        if index is None:
            return
        if is_folder:
            self._request_index_build(f"{verb} {os.path.basename(old)}: updating the index in the background")
            return
        for path in (old, new):
            try:
                index.invalidate(path)
            except OSError:
                pass  # a file that cannot be read is not in the index; the next build says so

    def _follow_path_state(self, old: str, new: str) -> None:
        """The frame's own records of the files below ``old`` (the saves it has seen, the history that is shown, the autosave clock) are
        those of the same files below ``new``."""
        seen = getattr(self, "_mtimes", None) or {}
        for path in [path for path in seen if fileops.is_below(path, old)]:
            seen[fileops.relocate(path, old, new)] = seen.pop(path)
        for path in [path for path in self._dirty_since if fileops.is_below(path, old)]:
            self._dirty_since[fileops.relocate(path, old, new)] = self._dirty_since.pop(path)
        if self._history_path and fileops.is_below(self._history_path, old):
            self._history_path = fileops.relocate(self._history_path, old, new)
            self.refresh_history()  # its rows name the revisions of the old path

    def _expanded_folders(self, path: str) -> list:
        """The folders at or below ``path`` that the tree shows open, the outermost first."""
        found: list = []

        def visit(iterator) -> None:
            if self.tree.row_expanded(self.tree_store.get_path(iterator)):
                found.append(self.tree_store[iterator][1])
                child = self.tree_store.iter_children(iterator)
                while child is not None:
                    visit(child)
                    child = self.tree_store.iter_next(child)

        node = self._loaded_iter(path)
        if node is not None:
            visit(node)
        return found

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
