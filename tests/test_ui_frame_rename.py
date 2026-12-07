"""Rename and move of files and folders from the Files tree and the File menu, and everything that follows them.

Rename... (F2) and Move... ask in the dialogs of the frame; ``rename_to`` and ``move_to`` are what the answers call. A file or folder
that is open in editors keeps its editors: the Howl buffers belong to the new path with their text (also the part that is not saved),
the tabs say the new name, the Files tree shows the new place and keeps its folders open, the local history of the files goes with
them, and the index knows the definitions at their new place. What would overwrite something, or lose it, is refused with a reason
in the status line, and nothing changes on the disk.

Needs PyGObject with GTK 4, a display and libhowl.so.
"""

import os
import unittest

from ogmkdev.kit.dialogs import Scripted
from ogmkdev.settings import SettingsStore
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, read, walk, write
from tests.test_ui_frame_menus import flatten
from tests.test_ui_frame_newfiles import names_in, open_folder_row

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # noqa: E402

    from ogmkdev.frame import theme  # noqa: E402
    from ogmkdev.frame.window import Frame  # noqa: E402
except Exception:  # pragma: no cover - reported as a skip
    pass


def tab_labels(frame):
    """The names that the tabs of the editors show, in the order of the pages."""
    return sorted(label.get_text() for label in frame.area.labels.values())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class MenuTests(FrameTestCase):
    def test_the_file_menu_and_the_tree_menu_offer_rename_and_move(self):
        frame = self.frame()
        bar = [(path, label, action) for path, label, action in flatten(frame._menu_model)]
        self.assertIn((("File",), "Rename...", "win.rename"), bar)
        self.assertIn((("File",), "Move...", "win.move"), bar)
        tree = [label for _path, label, _action in flatten(frame.context_model("tree"))]
        self.assertEqual(["New File...", "New Folder...", "Rename...", "Move...", "Copy Path"], tree)

    def test_rename_is_on_f2(self):
        frame = self.frame()
        self.assertEqual(["F2"], list(self.app.get_accels_for_action("win.rename")))
        self.assertEqual([], list(self.app.get_accels_for_action("win.move")), "Move has no key")
        self.assertTrue(frame.lookup_action("rename") is not None and frame.lookup_action("move") is not None)

    def test_the_context_menu_of_the_tree_shows_them(self):
        docs = os.path.join(self.folder, "docs")
        os.makedirs(docs)
        write(self.folder, "docs/a.txt", "a")
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(docs) is not None, timeout=10))
        path = frame.tree_store.get_path(frame._loaded_iter(docs))
        cell = frame.tree.get_cell_area(path, frame.tree.get_column(1))
        view_x, view_y = frame.tree.convert_bin_window_to_widget_coords(cell.x + 4, cell.y + cell.height // 2)
        frame._on_tree_pressed(None, 1, view_x, view_y)
        self.assertTrue(pump_until(lambda: frame._tree_popover.get_mapped(), timeout=5))
        labels = [widget.get_label() for widget in walk(frame._tree_popover) if isinstance(widget, Gtk.Label)]
        for entry in ("Rename...", "Move..."):
            self.assertIn(entry, labels)
        frame._tree_popover.popdown()
        pump_until(lambda: not frame._tree_popover.get_mapped(), timeout=3)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class WhatToChangeTests(FrameTestCase):
    def test_it_is_the_row_the_menu_was_opened_on(self):
        path = write(self.folder, "a.txt", "a")
        other = write(self.folder, "b.txt", "b")
        frame = self.frame([other])
        self.focus(frame, other)
        frame._tree_target = path
        self.assertEqual(path, frame.entry_to_change())

    def test_it_is_the_open_file_when_the_tree_does_not_have_the_focus(self):
        selected = write(self.folder, "a.txt", "a")
        other = write(self.folder, "b.txt", "b")
        frame = self.frame([other])
        self.focus(frame, other)
        self.assertTrue(pump_until(lambda: frame.reveal_in_tree(selected), timeout=10))
        frame.editors.focus(frame.area.current_page())
        self.assertFalse(frame.tree.is_focus())
        self.assertEqual(other, frame.entry_to_change(), "F2 in the editor renames the file that is edited, not a row of the tree")

    def test_it_is_the_selected_row_while_the_tree_has_the_focus(self):
        selected = write(self.folder, "a.txt", "a")
        other = write(self.folder, "b.txt", "b")
        frame = self.frame([other])
        self.focus(frame, other)
        self.assertTrue(pump_until(lambda: frame.reveal_in_tree(selected), timeout=10))
        frame.tree.grab_focus()
        self.assertTrue(pump_until(frame.tree.is_focus, timeout=5))
        self.assertEqual(selected, frame.entry_to_change())

    def test_nothing_open_and_nothing_selected_says_so(self):
        frame = self.frame()
        frame.tree.get_selection().unselect_all()
        frame._tree_target = ""
        frame.rename_path()
        self.assertEqual("no file or folder to rename", frame.status.get_text())
        frame.move_path()
        self.assertEqual("no file or folder to move", frame.status.get_text())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DialogTests(FrameTestCase):
    def test_rename_asks_for_the_name_and_checks_it_while_it_is_typed(self):
        path = write(self.folder, "a.txt", "x")
        write(self.folder, "taken.txt", "y")
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted("b.txt")
        frame._tree_target = path
        frame.rename_path()
        asked = frame.manage.dialogs.backend.shown[-1]
        self.assertEqual(("Rename", "a.txt"), (asked.title, asked.default), "the name it has is what is offered")
        self.assertEqual("taken.txt exists already", asked.validate("taken.txt"))
        self.assertEqual("that is its name already", asked.validate("a.txt"))
        self.assertIn("Move...", asked.validate("sub/a.txt"))
        self.assertIsNone(asked.validate("c.txt"))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "b.txt")))
        self.assertFalse(os.path.exists(path))
        self.assertEqual("", frame._tree_target, "the row the menu was opened on is forgotten")

    def test_an_answer_the_check_refuses_changes_nothing(self):
        path = write(self.folder, "a.txt", "x")
        write(self.folder, "taken.txt", "y")
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted("taken.txt")
        frame._tree_target = path
        frame.rename_path()
        self.assertTrue(os.path.isfile(path))
        self.assertEqual("x", read(path))
        self.assertEqual("y", read(os.path.join(self.folder, "taken.txt")))

    def test_move_asks_for_the_folder_near_where_the_entry_is(self):
        path = write(self.folder, "src/a.txt", "x")
        target = os.path.join(self.folder, "lib")
        os.makedirs(target)
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted(target)
        frame._tree_target = path
        frame.move_path()
        asked = frame.manage.dialogs.backend.shown[-1]
        self.assertEqual(("Move a.txt to", "Move", os.path.dirname(path)), (asked.title, asked.accept, asked.start))
        self.assertTrue(os.path.isfile(os.path.join(target, "a.txt")))
        self.assertFalse(os.path.exists(path))

    def test_a_cancelled_question_changes_nothing(self):
        path = write(self.folder, "a.txt", "x")
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted(None, None)
        frame._tree_target = path
        frame.rename_path()
        frame._tree_target = path
        frame.move_path()
        self.assertEqual("x", read(path))
        self.assertEqual(["a.txt"], sorted(name for name in os.listdir(self.folder) if not name.startswith(".")))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class RenameTests(FrameTestCase):
    def test_a_file_that_is_not_open_is_renamed_and_the_tree_shows_it(self):
        path = write(self.folder, "notes.txt", "n")
        write(self.folder, "zzz.txt", "z")
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        renamed = frame.rename_to(path, "memo.txt")
        self.assertEqual(os.path.join(self.folder, "memo.txt"), renamed)
        self.assertEqual(["memo.txt", "zzz.txt"], [name for name in names_in(frame, self.folder) if name.endswith(".txt")],
                         "the new name stands in its place in the list, the old one is gone")
        self.assertEqual(renamed, frame.selected_tree_path(), "the renamed entry is selected")
        self.assertIn("renamed notes.txt to memo.txt", frame.status.get_text())

    def test_an_open_file_keeps_its_editor_and_follows_to_the_new_name(self):
        path = write(self.folder, "notes.txt", "one\ntwo\n")
        frame = self.frame([path])
        self.focus(frame, path)
        renamed = frame.rename_to(path, "memo.txt")
        target = os.path.join(self.folder, "memo.txt")
        self.assertEqual(target, renamed)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == target, timeout=10),
                        "the Howl editor shows the file under its new name")
        self.assertIn(target, frame.editors.files())
        self.assertNotIn(path, frame.editors.files(), "the old path is in no editor any more")
        self.assertEqual({target}, set(frame.area.pages.values()))
        self.assertEqual(["memo.txt"], tab_labels(frame))
        self.assertEqual(target, frame.area.current_path())
        self.assertEqual("one\ntwo\n", frame.editors.text(target))
        self.assertTrue(pump_until(lambda: frame.position.get_text().startswith("memo.txt"), timeout=10),
                        "the status line follows with the next poll")

    def test_unsaved_text_is_not_lost_and_the_save_goes_to_the_new_name(self):
        path = write(self.folder, "notes.txt", "one\ntwo\n")
        frame = self.frame([path])
        self.focus(frame, path)
        frame.editors.insert_before(path, 1, "typed\n")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("modified") is True))
        target = frame.rename_to(path, "memo.txt")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == target, timeout=10))
        self.assertTrue(frame.editors.status()["modified"], "it is still not saved")
        self.assertEqual("typed\none\ntwo\n", frame.editors.text(target), "what was typed is in the buffer of the new name")
        self.assertEqual("one\ntwo\n", read(target), "the file on the disk is what it was")
        frame.editors.command("save")
        self.assertTrue(pump_until(lambda: read(target) == "typed\none\ntwo\n", timeout=15), read(target))
        self.assertFalse(os.path.exists(path), "the save does not make the old file again")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("modified") is False, timeout=15))

    def test_the_undo_history_goes_with_the_buffer(self):
        path = write(self.folder, "notes.txt", "one\n")
        frame = self.frame([path])
        self.focus(frame, path)
        frame.editors.insert_before(path, 1, "typed\n")
        self.assertTrue(pump_until(lambda: frame.editors.text(path) == "typed\none\n"))
        target = frame.rename_to(path, "memo.txt")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == target, timeout=10))
        self.assertTrue(frame.editors.command("editor-undo"))
        self.assertTrue(pump_until(lambda: frame.editors.text(target) == "one\n", timeout=10), frame.editors.text(target))

    def test_the_new_name_gives_the_editor_the_mode_and_the_tab_the_colour_of_its_language(self):
        path = write(self.folder, "notes.txt", "= Title\n- item **bold**\n")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertNotEqual("baredown", frame.editors.status()["mode"])
        target = frame.rename_to(path, "notes.bd")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("mode") == "baredown", timeout=10),
                        frame.editors.status())
        page = frame.area.current_page()
        self.assertEqual("baredown", frame.area.languages[page])
        self.assertEqual(target, frame.area.pages[page])

    def test_the_local_history_goes_with_the_file(self):
        path = write(self.folder, "notes.txt", "one\n")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertTrue(pump_until(lambda: frame.local_history.revisions(path), timeout=10), "the history has the state it was opened in")
        frame.local_history.snapshot(path, "two\n", "save")
        before = [revision.label for revision in frame.local_history.revisions(path)]
        target = frame.rename_to(path, "memo.txt")
        self.assertEqual(before, [revision.label for revision in frame.local_history.revisions(target)])
        self.assertEqual([], frame.local_history.revisions(path))
        self.assertTrue(pump_until(lambda: frame._history_path == target, timeout=10))
        self.assertEqual(len(before), len(frame.hist_store), "the history that is shown is that of the new name")

    def test_a_name_that_exists_is_refused_with_the_reason_and_nothing_changes(self):
        path = write(self.folder, "a.txt", "a")
        write(self.folder, "b.txt", "b")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertIsNone(frame.rename_to(path, "b.txt"))
        self.assertEqual("b.txt exists already", frame.status.get_text())
        self.assertEqual("a", read(path))
        self.assertEqual("b", read(os.path.join(self.folder, "b.txt")))
        self.assertIn(path, frame.editors.files())
        self.assertIsNone(frame.rename_to(path, "x/y.txt"))
        self.assertIn("Move...", frame.status.get_text())

    def test_the_project_folder_is_not_renamed(self):
        frame = self.frame()
        self.assertIsNone(frame.rename_to(self.folder, "elsewhere"))
        self.assertIn("is a project folder", frame.status.get_text())
        self.assertTrue(os.path.isdir(self.folder))
        self.assertIsNone(frame.move_to(self.folder, os.path.dirname(os.path.dirname(self.folder))))
        self.assertTrue(os.path.isdir(self.folder))

    def test_a_folder_that_holds_the_project_folder_is_not_renamed_either(self):
        frame = self.frame()
        parent = os.path.dirname(self.folder)
        self.assertIsNone(frame.rename_to(parent, "elsewhere"))
        self.assertIn("project folder", frame.status.get_text())
        self.assertTrue(os.path.isdir(self.folder))

    def test_an_entry_that_went_away_is_said_so(self):
        path = write(self.folder, "a.txt", "a")
        frame = self.frame()
        os.remove(path)
        self.assertIsNone(frame.rename_to(path, "b.txt"))
        self.assertEqual("a.txt is not there any more", frame.status.get_text())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class MoveTests(FrameTestCase):
    def test_a_file_moves_into_a_folder_and_the_tree_shows_it_there(self):
        path = write(self.folder, "Cart.php", "<?php\nclass Cart {}\n")
        target = os.path.join(self.folder, "src")
        os.makedirs(target)
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        open_folder_row(frame, target)
        moved = frame.move_to(path, target)
        self.assertEqual(os.path.join(target, "Cart.php"), moved)
        self.assertNotIn("Cart.php", names_in(frame, self.folder))
        self.assertEqual(["Cart.php"], names_in(frame, target))
        self.assertEqual(moved, frame.selected_tree_path())
        self.assertIn("moved Cart.php to src", frame.status.get_text())

    def test_an_open_file_follows_and_the_index_knows_it_at_the_new_place(self):
        path = write(self.folder, "Cart.php", "<?php\nclass Cart {}\n")
        target = os.path.join(self.folder, "src")
        os.makedirs(target)
        frame = self.frame([path])
        self.focus(frame, path)
        self.wait_for_index(frame, "Cart")
        moved = frame.move_to(path, target)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == moved, timeout=10))
        self.assertIn(moved, frame.editors.files())
        self.assertNotIn(path, frame.editors.files())
        self.assertEqual(moved, frame.area.current_path())
        self.assertEqual(["Cart.php"], tab_labels(frame))
        self.assertEqual([moved], [symbol.file for symbol in frame.index.find("Cart")], "the definition is at the new place")

    def test_a_folder_moves_with_its_open_files_and_keeps_its_open_folders_open(self):
        first = write(self.folder, "old/pkg/a.php", "<?php\nclass A {}\n")
        second = write(self.folder, "old/pkg/deep/b.php", "<?php\nclass B {}\n")
        target = os.path.join(self.folder, "new")
        os.makedirs(target)
        frame = self.frame([first, second])
        self.focus(frame, second)
        folder = os.path.join(self.folder, "old", "pkg")
        self.assertTrue(pump_until(lambda: frame.reveal_in_tree(second), timeout=10))
        open_folder_row(frame, os.path.join(folder, "deep"))
        self.assertTrue(frame.tree.row_expanded(frame.tree_store.get_path(frame._loaded_iter(os.path.join(folder, "deep")))))
        moved = frame.move_to(folder, target)
        self.assertEqual(os.path.join(target, "pkg"), moved)
        expected = {os.path.join(moved, "a.php"), os.path.join(moved, "deep", "b.php")}
        self.assertEqual(expected, set(frame.area.pages.values()))
        self.assertLessEqual(expected, set(frame.editors.files()))
        self.assertNotIn(first, frame.editors.files())
        self.assertNotIn(second, frame.editors.files())
        self.assertEqual(["a.php", "b.php"], tab_labels(frame))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == os.path.join(moved, "deep", "b.php"),
                                   timeout=10))
        for opened in (moved, os.path.join(moved, "deep")):
            row = frame._loaded_iter(opened)
            self.assertIsNotNone(row, f"{opened} is in the tree")
            self.assertTrue(frame.tree.row_expanded(frame.tree_store.get_path(row)), f"{opened} stays open")
        self.assertFalse(os.path.exists(folder))

    def test_a_folder_that_was_closed_stays_closed(self):
        write(self.folder, "old/pkg/a.php", "<?php\n")
        target = os.path.join(self.folder, "new")
        os.makedirs(target)
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        open_folder_row(frame, os.path.join(self.folder, "old"))
        folder = os.path.join(self.folder, "old", "pkg")
        self.assertFalse(frame.tree.row_expanded(frame.tree_store.get_path(frame._loaded_iter(folder))))
        open_folder_row(frame, target)
        moved = frame.move_to(folder, target)
        row = frame._loaded_iter(moved)
        self.assertIsNotNone(row)
        self.assertFalse(frame.tree.row_expanded(frame.tree_store.get_path(row)), "selecting the folder does not open it")
        self.assertEqual(moved, frame.selected_tree_path())

    def test_a_folder_cannot_be_moved_into_itself(self):
        write(self.folder, "pkg/sub/a.txt", "a")
        frame = self.frame()
        folder = os.path.join(self.folder, "pkg")
        self.assertIsNone(frame.move_to(folder, os.path.join(folder, "sub")))
        self.assertIn("cannot be moved into itself", frame.status.get_text())
        self.assertTrue(os.path.isfile(os.path.join(folder, "sub", "a.txt")))

    def test_a_name_that_is_taken_in_the_target_is_refused(self):
        path = write(self.folder, "a.txt", "mine")
        write(self.folder, "lib/a.txt", "theirs")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertIsNone(frame.move_to(path, os.path.join(self.folder, "lib")))
        self.assertIn("a.txt exists already in", frame.status.get_text())
        self.assertEqual("theirs", read(os.path.join(self.folder, "lib", "a.txt")))
        self.assertIn(path, frame.editors.files())

    def test_a_file_that_leaves_the_project_hangs_loose_in_the_tree(self):
        path = write(self.folder, "a.txt", "a")
        outside = os.path.join(os.path.dirname(self.folder), "outside")
        os.makedirs(outside)
        frame = self.frame([path])
        self.focus(frame, path)
        moved = frame.move_to(path, outside)
        self.assertEqual(os.path.join(outside, "a.txt"), moved)
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == moved, timeout=10))
        self.assertNotIn("a.txt", names_in(frame, self.folder))
        loose = frame._loose_iter()
        self.assertIsNotNone(loose, "the file is open, so the tree keeps it under Loose files")
        self.assertIn(moved, [frame.tree_store[child][1] for child in _children(frame, loose)])  # Howl is one: other windows' files too
        self.assertNotIn(path, [frame.tree_store[child][1] for child in _children(frame, loose)])


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class OtherWindowTests(FrameTestCase):
    """Howl is one process and a buffer is one buffer, whichever window shows it: the other windows follow with their tabs and trees."""

    def test_a_second_window_of_the_project_follows_with_its_tab_and_its_tree(self):
        path = write(self.folder, "docs/a.txt", "a")
        docs = os.path.join(self.folder, "docs")
        first, second = self.frame([path]), self.frame([path])
        self.assertTrue(pump_until(lambda: second.reveal_in_tree(path), timeout=10))
        self.focus(first, path)
        renamed = first.rename_to(path, "b.txt")
        for frame in (first, second):
            self.assertEqual([renamed], list(frame.area.pages.values()))
            self.assertEqual(["b.txt"], tab_labels(frame))
        self.assertEqual(["b.txt"], names_in(second, docs), "its tree shows the new name")

    def test_a_folder_that_moves_takes_the_tabs_of_the_other_window_with_it(self):
        path = write(self.folder, "old/pkg/a.txt", "a")
        target = os.path.join(self.folder, "new")
        os.makedirs(target)
        first, second = self.frame([path]), self.frame([path])
        self.focus(first, path)
        moved = first.move_to(os.path.join(self.folder, "old", "pkg"), target)
        self.assertEqual([os.path.join(moved, "a.txt")], list(second.area.pages.values()))
        self.assertEqual(["a.txt"], tab_labels(second))
        self.assertIsNotNone(second._loaded_iter(moved), "its tree has the folder at the new place")
        self.assertIsNone(second._loaded_iter(os.path.join(self.folder, "old", "pkg")))

    def window_on(self, folder, files=()):
        """A second window, on the project ``folder``, with ``files`` open."""
        os.makedirs(folder, exist_ok=True)
        window = Frame(self.app, folder, list(files), "light", "blend")
        self._frames.append(window)
        window.present()
        self.assertTrue(pump_until(lambda: window.editors.status() is not None, timeout=40))
        return window

    def test_a_window_of_another_project_that_shows_the_file_loose_follows_too(self):
        path = write(self.folder, "a.txt", "a")
        first = self.frame([path])
        other = self.window_on(os.path.join(self._directory.name, "elsewhere"), [path])
        self.assertTrue(pump_until(lambda: other._loose_iter() is not None, timeout=10),
                        "it is no file of the project of the other window: loose")
        renamed = first.rename_to(path, "b.txt")
        self.assertEqual([renamed], list(other.area.pages.values()))
        rows = [other.tree_store[child][1] for child in _children(other, other._loose_iter())]
        self.assertIn(renamed, rows)
        self.assertNotIn(path, rows)

    def test_the_project_folder_of_another_window_is_not_renamed_either(self):
        nested = os.path.join(self.folder, "nested")
        first = self.frame()
        self.window_on(nested)
        self.assertIsNone(first.rename_to(nested, "renamed"))
        self.assertIn("nested is a project folder", first.status.get_text())
        self.assertTrue(os.path.isdir(nested))
        self.assertIsNone(first.move_to(nested, os.path.join(self.folder, "elsewhere")), "nor moved")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class MarksTests(FrameTestCase):
    """The marks of the folders (the roles, the rules, the ignored and the hidden folders of the project settings) that name the entry by
    its path follow it. A name or a pattern names every folder it fits, so it stays; the status line says when one no longer applies."""

    def marks(self):
        return SettingsStore(self.folder).read("project")

    def settings_file(self):
        return os.path.join(self.folder, ".editorconfig")

    def wait_for_build(self, frame):
        """Until the index build that the rename asked for is delivered (the status line says so)."""
        self.assertTrue(pump_until(lambda: frame.status.get_text().startswith("index ready") and not frame._index_builder.busy, timeout=60),
                        "the index was not built again")

    def test_a_rule_of_the_folder_follows_it_with_its_colour(self):
        write(self.folder, "docs/api/index.md", "# api")
        SettingsStore(self.folder).apply("project", {"ogmkdev_folder_rules": "docs/api=build"})
        frame = self.frame()
        docs = os.path.join(self.folder, "docs")
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        open_folder_row(frame, docs)
        old = os.path.join(docs, "api")
        self.assertEqual(theme.role_colour("light", "build"), frame.tree_store[frame._loaded_iter(old)][3])
        new = frame.rename_to(old, "reference")
        self.assertEqual(os.path.join(docs, "reference"), new)
        self.assertEqual("docs/reference=build", self.marks()["ogmkdev_folder_rules"])
        self.assertEqual("build", frame.workspace.role(new))
        self.assertIsNone(frame.workspace.role(old))
        self.assertEqual(theme.role_colour("light", "build"), frame.tree_store[frame._loaded_iter(new)][3], "the row keeps its colour")

    def test_a_rule_follows_a_move_too(self):
        write(self.folder, "docs/api/index.md", "# api")
        os.makedirs(os.path.join(self.folder, "site"))
        SettingsStore(self.folder).apply("project", {"ogmkdev_folder_rules": "docs/api=assets"})
        frame = self.frame()
        moved = frame.move_to(os.path.join(self.folder, "docs", "api"), os.path.join(self.folder, "site"))
        self.assertEqual(os.path.join(self.folder, "site", "api"), moved)
        self.assertEqual("site/api=assets", self.marks()["ogmkdev_folder_rules"])
        self.assertEqual(theme.role_colour("light", "assets"), frame.tree_store[frame._loaded_iter(moved)][3])

    def test_the_tree_is_not_built_again_so_the_open_folders_stay_open(self):
        write(self.folder, "docs/api/index.md", "# api")
        write(self.folder, "src/deep/a.txt", "a")
        SettingsStore(self.folder).apply("project", {"ogmkdev_folder_rules": "docs/api=build"})
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        open_folder_row(frame, os.path.join(self.folder, "src"))
        open_folder_row(frame, os.path.join(self.folder, "src", "deep"))
        frame.rename_to(os.path.join(self.folder, "docs", "api"), "reference")
        for opened in (os.path.join(self.folder, "src"), os.path.join(self.folder, "src", "deep")):
            self.assertTrue(frame.tree.row_expanded(frame.tree_store.get_path(frame._loaded_iter(opened))), f"{opened} stays open")

    def test_an_ignored_folder_below_the_renamed_folder_stays_ignored_and_out_of_the_index(self):
        write(self.folder, "web/Page.php", "<?php\nclass Page {}\n")
        write(self.folder, "web/generated/Gen.php", "<?php\nclass Gen {}\n")
        SettingsStore(self.folder).apply("project", {"ogmkdev_exclude": "web/generated"})
        frame = self.frame()
        self.wait_for_index(frame, "Page")
        self.assertEqual([], frame.index.find("Gen"), "ignored: not in the index")
        site = frame.rename_to(os.path.join(self.folder, "web"), "site")
        self.assertEqual("site/generated", self.marks()["ogmkdev_exclude"])
        self.assertTrue(frame.workspace.is_excluded(os.path.join(site, "generated")))
        self.assertFalse(frame.workspace.is_excluded(os.path.join(self.folder, "web", "generated")))
        self.wait_for_build(frame)
        self.assertEqual([os.path.join(site, "Page.php")], [symbol.file for symbol in frame.index.find("Page")])
        self.assertEqual([], frame.index.find("Gen"), "it is still ignored at its new place")
        open_folder_row(frame, site)
        self.assertEqual(["Page.php"], names_in(frame, site), "and the tree does not show it")

    def test_an_ignored_file_stays_ignored_under_its_new_name(self):
        generated = write(self.folder, "src/gen.php", "<?php\nclass Gen {}\n")
        write(self.folder, "src/Real.php", "<?php\nclass Real {}\n")
        SettingsStore(self.folder).apply("project", {"ogmkdev_exclude": "src/gen.php"})
        frame = self.frame([generated])
        self.wait_for_index(frame, "Real")
        self.focus(frame, generated)
        renamed = frame.rename_to(generated, "generated.php")
        self.assertEqual("src/generated.php", self.marks()["ogmkdev_exclude"])
        self.assertTrue(frame.workspace.is_excluded(renamed))
        self.wait_for_build(frame)
        self.assertEqual([], frame.index.find("Gen"), "the new name is not read into the index")
        self.assertNotEqual([], frame.index.find("Real"))
        self.assertIsNotNone(frame._loose_iter(), "it is open and ignored, so it hangs loose in the tree")

    def test_a_hidden_folder_stays_hidden_but_indexed(self):
        write(self.folder, "pkg/Shown.php", "<?php\nclass Shown {}\n")
        write(self.folder, "pkg/include/Inc.php", "<?php\nclass Inc {}\n")
        SettingsStore(self.folder).apply("project", {"ogmkdev_hide": "pkg/include"})
        frame = self.frame()
        self.wait_for_index(frame, "Shown", "Inc")
        renamed = frame.rename_to(os.path.join(self.folder, "pkg"), "package")
        self.assertEqual("package/include", self.marks()["ogmkdev_hide"])
        self.assertTrue(frame.workspace.is_concealed(os.path.join(renamed, "include")))
        self.wait_for_build(frame)
        self.assertEqual([os.path.join(renamed, "include", "Inc.php")], [symbol.file for symbol in frame.index.find("Inc")])
        open_folder_row(frame, renamed)
        self.assertEqual(["Shown.php"], names_in(frame, renamed), "hidden from the tree")

    def test_a_name_in_the_ignored_folders_stays_and_the_status_says_it_no_longer_applies(self):
        lib = write(self.folder, "vendor/Lib.php", "<?php\nclass Lib {}\n")
        src = os.path.join(self.folder, "src")
        os.makedirs(src)
        SettingsStore(self.folder).apply("project", {"ogmkdev_exclude": "vendor"})
        frame = self.frame([lib])
        self.focus(frame, lib)
        moved = frame.move_to(lib, src)
        self.assertEqual("vendor", self.marks()["ogmkdev_exclude"], "a name names every folder of that name: it is not moved")
        self.assertIn("'vendor' no longer applies to it", frame.status.get_text())
        self.assertFalse(frame.workspace.is_hidden(moved))
        open_folder_row(frame, src)
        self.assertEqual(["Lib.php"], names_in(frame, src), "out of vendor it is shown")

    def test_an_entry_that_gets_an_ignored_name_leaves_the_tree_and_the_status_says_so(self):
        write(self.folder, "lib/A.php", "<?php\nclass A {}\n")
        write(self.folder, "src/B.php", "<?php\nclass B {}\n")
        SettingsStore(self.folder).apply("project", {"ogmkdev_exclude": "vendor"})
        frame = self.frame()
        self.wait_for_index(frame, "A", "B")
        renamed = frame.rename_to(os.path.join(self.folder, "lib"), "vendor")
        self.assertEqual(os.path.join(self.folder, "vendor"), renamed)
        self.assertIn("it is not shown in the tree there", frame.status.get_text())
        self.assertNotIn("vendor", names_in(frame, self.folder))
        self.assertNotIn("lib", names_in(frame, self.folder))
        self.assertTrue(pump_until(lambda: frame.index.find("A") == [] and frame.index.find("B") != [], timeout=60),
                        "ignored now: the index drops it")

    def test_a_folder_at_the_top_level_cannot_keep_a_path_mark_and_the_status_says_so(self):
        write(self.folder, "web/css/site.css", "a {}")
        SettingsStore(self.folder).apply("project", {"ogmkdev_folder_rules": "web/css=assets"})
        frame = self.frame()
        moved = frame.move_to(os.path.join(self.folder, "web", "css"), self.folder)
        self.assertEqual(os.path.join(self.folder, "css"), moved)
        self.assertEqual("web/css=assets", self.marks()["ogmkdev_folder_rules"], "css would mark every folder of that name")
        self.assertIn("the marks of web/css stay behind", frame.status.get_text())

    def test_nothing_is_written_when_no_mark_names_the_entry(self):
        write(self.folder, "docs/api/index.md", "# api")
        SettingsStore(self.folder).apply("project", {"ogmkdev_exclude": "vendor"})
        before = read(self.settings_file())
        frame = self.frame()
        frame.rename_to(os.path.join(self.folder, "docs", "api"), "reference")
        self.assertEqual(before, read(self.settings_file()))

    def test_no_settings_file_is_made_for_an_entry_that_no_mark_names(self):
        write(self.folder, "docs/api/index.md", "# api")
        frame = self.frame()
        frame.rename_to(os.path.join(self.folder, "docs", "api"), "reference")
        self.assertFalse(os.path.exists(self.settings_file()))

    def test_another_project_folder_with_the_same_path_keeps_the_marks(self):
        write(self.folder, "docs/api/a.md", "a")
        other = os.path.join(self._directory.name, "other")
        write(other, "docs/api/b.md", "b")
        SettingsStore(self.folder).apply("project", {"ogmkdev_folder_rules": "docs/api=build"})
        frame = self.frame()
        frame._add_workspace_folder(other)
        frame.rename_to(os.path.join(self.folder, "docs", "api"), "reference")
        self.assertEqual("docs/api=build", self.marks()["ogmkdev_folder_rules"], "the mark is the one of the other folder too")
        self.assertEqual("build", frame.workspace.role(os.path.join(other, "docs", "api")))


def _children(frame, node):
    child = frame.tree_store.iter_children(node)
    while child is not None:
        yield child
        child = frame.tree_store.iter_next(child)


if __name__ == "__main__":
    unittest.main()
