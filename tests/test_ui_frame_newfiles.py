"""Making files and folders from the frame, saving a new buffer as a file, and a Files tree that follows the disk.

New File... (File menu and the right-click menu of the tree) asks for a name, which may name folders, makes the file from the file
template of its extension and opens it. Save As of a buffer that has no file yet opens a native dialog in the project folder (it did
not open at all once: the dialog was asked for something GTK 4 does not have, and for the folder "" of a buffer without a path).
Whatever is made, saved or changed by another program shows in the tree, and an open folder stays open.

Needs PyGObject with GTK 4, a display and libhowl.so.
"""

import os
import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, read, walk, write
from tests.test_ui_frame_menus import flatten

try:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk  # noqa: E402
except Exception:  # pragma: no cover - reported as a skip
    pass


def names_in(frame, path):
    """The names of the rows below the folder row of ``path`` in the Files tree, in the order of the tree."""
    store = frame.tree_store
    node = frame._loaded_iter(path)
    assert node is not None, f"{path} is not loaded in the tree"
    return [store[child][0] for child in _children(store, node)]


def _children(store, node):
    child = store.iter_children(node)
    while child is not None:
        yield child
        child = store.iter_next(child)


def open_folder_row(frame, path):
    """Expands the row of a folder, as a click on its arrow does: the tree reads the folder."""
    node = frame._loaded_iter(path)
    assert node is not None, f"{path} is not loaded in the tree"
    frame.tree.expand_row(frame.tree_store.get_path(node), False)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class NewFileTests(FrameTestCase):
    def test_the_file_menu_and_the_tree_menu_offer_new_file_and_new_folder(self):
        frame = self.frame()
        bar = [(path, label, action) for path, label, action in flatten(frame._menu_model)]
        self.assertIn((("File",), "New File...", "win.new-file"), bar)
        tree = [label for _path, label, _action in flatten(frame.context_model("tree"))]
        self.assertEqual(["New File...", "New Folder...", "Rename...", "Move...", "Copy Path"], tree)

    def test_a_new_file_is_made_opened_and_shown_in_the_tree(self):
        write(self.folder, "README.md", "# shop\n")
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        created = frame.create_file_named(self.folder, "notes.txt")
        self.assertEqual(os.path.join(self.folder, "notes.txt"), created)
        self.assertTrue(os.path.isfile(created))
        self.wait_for_file(frame, created)
        self.assertIn("notes.txt", names_in(frame, self.folder))
        self.assertIn("created", frame.status.get_text())

    def test_the_name_of_a_file_may_name_folders_which_are_made(self):
        frame = self.frame()
        created = frame.create_file_named(self.folder, "src/shop/Cart.php")
        self.assertEqual(os.path.join(self.folder, "src", "shop", "Cart.php"), created)
        self.assertTrue(os.path.isfile(created))
        self.assertIn("<?php", read(created), "the file template of .php is used")
        self.assertIn("src", names_in(frame, self.folder), "the first folder that is new shows in the tree")

    def test_a_name_that_leaves_the_folder_makes_nothing_and_says_why(self):
        frame = self.frame()
        for name in ("../outside.txt", "/tmp/outside.txt", "a//b.txt", "folder/"):
            with self.subTest(name=name):
                self.assertIsNone(frame.create_file_named(self.folder, name))
                self.assertIn("path below the folder", frame.status.get_text())
        self.assertEqual([], [entry for entry in os.listdir(self.folder) if entry != ".ogmkdev"])

    def test_a_file_that_exists_is_not_replaced(self):
        existing = write(self.folder, "keep.txt", "mine\n")
        frame = self.frame()
        self.assertIsNone(frame.create_file_named(self.folder, "keep.txt"))
        self.assertEqual("mine\n", read(existing))
        self.assertIn("exists already", frame.status.get_text())

    def test_new_file_asks_for_the_name_and_goes_into_the_folder_of_the_open_file(self):
        source = write(self.folder, "src/App.txt", "app\n")
        frame = self.frame(files=[source])
        asked = []
        frame.ask_text = lambda title, label, on_ok: asked.append((title, label, on_ok))
        frame.new_file()
        self.assertEqual(1, len(asked))
        title, label, on_ok = asked[0]
        self.assertEqual("New file", title)
        self.assertIn("src", label, "the dialog names the folder the file goes into")
        on_ok("Other.txt")
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "src", "Other.txt")))

    def test_new_file_from_the_tree_goes_into_the_folder_that_was_clicked(self):
        write(self.folder, "docs/a.txt", "a\n")
        write(self.folder, "src/b.txt", "b\n")
        frame = self.frame()
        frame._tree_target = os.path.join(self.folder, "docs")
        asked = []
        frame.ask_text = lambda title, label, on_ok: asked.append(on_ok)
        frame.new_file()
        asked[0]("c.txt")
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "docs", "c.txt")))
        self.assertEqual("", frame._tree_target, "the row of the menu is used once")

    def test_new_folder_makes_the_folder_and_shows_it(self):
        frame = self.frame()
        made = frame.create_folder_named(self.folder, "assets/img")
        self.assertEqual(os.path.join(self.folder, "assets", "img"), made)
        self.assertTrue(os.path.isdir(made))
        self.assertIn("assets", names_in(frame, self.folder))
        self.assertIsNone(frame.create_folder_named(self.folder, "assets/img"))
        self.assertIn("exists already", frame.status.get_text())
        self.assertIsNone(frame.create_folder_named(self.folder, "../x"))

    def test_copy_path_puts_the_path_of_the_row_on_the_clipboard(self):
        write(self.folder, "a.txt", "a\n")
        frame = self.frame()
        copied = []
        frame.copy_text = copied.append
        frame._tree_target = os.path.join(self.folder, "a.txt")
        frame.copy_tree_path()
        self.assertEqual([os.path.join(self.folder, "a.txt")], copied)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TreeMenuTests(FrameTestCase):
    """The right-click menu of the Files tree is a popover, and a tree view takes no popover among its children."""

    def criticals(self):
        """A list that collects, from now until the test ends, the criticals of GTK about the place of a widget among its siblings
        (the one a popover on a tree view caused: its css node had no place beside the buttons of the columns)."""
        found = []

        def collect(_domain, _level, message, _data):
            if "gtk_css_node_insert_after" in message:
                found.append(message)

        handler = GLib.log_set_handler("Gtk", GLib.LogLevelFlags.LEVEL_CRITICAL, collect, None)
        self.addCleanup(GLib.log_remove_handler, "Gtk", handler)
        return found

    def test_the_popover_of_the_tree_belongs_to_the_scrolled_window_and_gtk_has_nothing_to_say(self):
        found = self.criticals()
        frame = self.frame()
        pump_until(lambda: False, timeout=0.3)
        self.assertEqual([], found)
        self.assertIs(frame.files_page, frame._tree_popover.get_parent(), "a tree view has the buttons of its columns as children")

    def test_a_right_click_on_a_row_selects_it_and_opens_the_menu_at_the_click(self):
        write(self.folder, "docs/a.txt", "a\n")
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        pump_until(lambda: False, timeout=0.5)
        docs = os.path.join(self.folder, "docs")
        path = frame.tree_store.get_path(frame._loaded_iter(docs))
        cell = frame.tree.get_cell_area(path, frame.tree.get_column(1))
        x, y = cell.x + 4, cell.y + cell.height // 2
        view_x, view_y = frame.tree.convert_bin_window_to_widget_coords(x, y)
        found = self.criticals()
        frame._on_tree_pressed(None, 1, view_x, view_y)
        self.assertTrue(pump_until(lambda: frame._tree_popover.get_mapped(), timeout=5))
        self.assertEqual(docs, frame._tree_target)
        self.assertEqual(docs, frame.selected_tree_path())
        rect = frame._tree_popover.get_pointing_to()[1]
        expected = frame.tree.translate_coordinates(frame.files_page, view_x, view_y)
        self.assertEqual((int(expected[0]), int(expected[1])), (rect.x, rect.y), "the menu opens where the pointer is")
        labels = [widget.get_label() for widget in walk(frame._tree_popover) if isinstance(widget, Gtk.Label)]
        for entry in ("New File...", "New Folder...", "Rename...", "Move...", "Copy Path"):
            self.assertIn(entry, labels)
        self.assertEqual([], found)
        frame._tree_popover.popdown()
        pump_until(lambda: not frame._tree_popover.get_mapped(), timeout=3)  # the popup is gone before its window is


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SaveNewFileTests(FrameTestCase):
    def test_save_as_of_a_buffer_without_a_file_opens_a_dialog_in_the_project_folder(self):
        frame = self.frame()
        frame.add_editor()
        self.assertTrue(pump_until(lambda: not os.path.isabs((frame.editors.status() or {}).get("path", "/")), timeout=20),
                        "the new editor has no file")
        frame.save_as()  # this raised AttributeError (GTK 4 has no overwrite confirmation to switch on)
        waiting = frame.manage.dialogs.backend.open  # the dialogs that wait for an answer
        self.assertEqual(1, len(waiting))
        native = waiting[-1]
        self.assertIsInstance(native, Gtk.FileChooserNative)
        self.assertEqual("Save As", native.get_title())
        self.assertEqual(Gtk.FileChooserAction.SAVE, native.get_action())
        self.assertTrue(pump_until(lambda: native.get_current_folder() is not None, timeout=10), "the dialog shows a folder")
        self.assertEqual(self.folder, native.get_current_folder().get_path())
        self.assertEqual("untitled.txt", native.get_current_name())
        self.assertIsNotNone(frame.manage.windows.modal(), "the question holds the input while it waits")
        native.destroy()
        waiting.clear()

    def test_a_buffer_without_a_file_is_saved_as_the_file_it_is_named(self):
        frame = self.frame()
        frame.add_editor()
        self.assertTrue(pump_until(lambda: not os.path.isabs((frame.editors.status() or {}).get("path", "/")), timeout=20))
        page = frame.area.current_page()
        self.assertIsNone(frame.area.current_path())
        target = os.path.join(self.folder, "fresh.txt")
        self.assertTrue(frame.save_as_path(target))
        self.assertTrue(os.path.isfile(target))
        self.assertEqual(target, frame.area.pages[page], "the tab is the one of the file")
        self.assertEqual("fresh.txt", frame.area.labels[page].get_text())
        self.assertEqual(target, frame.editors.status()["path"])
        self.assertIn("fresh.txt", names_in(frame, self.folder), "the tree shows the new file")
        self.assertIn("saved as", frame.status.get_text())

    def test_save_as_to_a_file_in_a_folder_the_tree_has_not_opened_leaves_that_folder_alone(self):
        write(self.folder, "deep/one/a.txt", "a\n")
        source = write(self.folder, "n.txt", "note\n")
        frame = self.frame(files=[source])
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        target = os.path.join(self.folder, "deep", "one", "copy.txt")
        self.assertTrue(frame.save_as_path(target))
        self.assertTrue(os.path.isfile(target))
        self.assertIsNone(frame._loaded_iter(os.path.join(self.folder, "deep", "one")),
                          "a folder that was not opened is read when it opens, not before")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TreeFollowsTheDiskTests(FrameTestCase):
    def test_sync_tree_shows_new_entries_in_their_place_and_drops_the_gone(self):
        write(self.folder, "b.txt", "b\n")
        write(self.folder, "d.txt", "d\n")
        os.makedirs(os.path.join(self.folder, "zdir"))
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        before = names_in(frame, self.folder)
        write(self.folder, "a.txt", "a\n")
        write(self.folder, "c.txt", "c\n")
        os.remove(os.path.join(self.folder, "d.txt"))
        frame.sync_tree(self.folder)
        after = names_in(frame, self.folder)
        self.assertEqual(sorted(set(before) - {"d.txt"} | {"a.txt", "c.txt"}, key=lambda n: (n != "zdir", n.lower())),
                         after)
        self.assertEqual(["zdir"], after[:1], "folders come first")

    def test_a_folder_that_is_opened_stays_open_with_its_entries(self):
        write(self.folder, "docs/a.txt", "a\n")
        os.makedirs(os.path.join(self.folder, "empty"))
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        docs = os.path.join(self.folder, "docs")
        self.assertIsNone(frame._loaded_iter(os.path.join(docs, "a.txt")), "a folder that was not opened is not read")
        open_folder_row(frame, docs)
        self.assertEqual(["a.txt"], names_in(frame, docs))
        self.assertTrue(frame.tree.row_expanded(frame.tree_store.get_path(frame._loaded_iter(docs))),
                        "the row is not shut by taking the row away that stood for its entries")

    def test_an_open_folder_stays_open_when_the_tree_syncs(self):
        write(self.folder, "docs/a.txt", "a\n")
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        docs = os.path.join(self.folder, "docs")
        open_folder_row(frame, docs)
        self.assertIn("a.txt", names_in(frame, docs))
        write(self.folder, "docs/b.txt", "b\n")
        write(self.folder, "top.txt", "t\n")
        frame.sync_tree(self.folder)
        self.assertTrue(frame.tree.row_expanded(frame.tree_store.get_path(frame._loaded_iter(docs))))
        frame.sync_tree(docs)
        self.assertEqual(["a.txt", "b.txt"], names_in(frame, docs))

    def test_hidden_names_are_not_shown(self):
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        os.makedirs(os.path.join(self.folder, "node_modules"))
        os.makedirs(os.path.join(self.folder, "__pycache__"))
        write(self.folder, "visible.txt", "v\n")
        frame.sync_tree(self.folder)
        shown = names_in(frame, self.folder)
        self.assertIn("visible.txt", shown)
        self.assertNotIn("node_modules", shown)
        self.assertNotIn("__pycache__", shown)

    def test_a_file_made_by_another_program_shows_in_the_tree(self):
        frame = self.frame()
        self.assertTrue(pump_until(lambda: frame._loaded_iter(self.folder) is not None, timeout=10))
        write(self.folder, "by_hand.txt", "x\n")
        self.assertTrue(pump_until(lambda: "by_hand.txt" in names_in(frame, self.folder), timeout=10),
                        "the folder monitor tells, and the tree reads the folder again")
        os.remove(os.path.join(self.folder, "by_hand.txt"))
        self.assertTrue(pump_until(lambda: "by_hand.txt" not in names_in(frame, self.folder), timeout=10))

    def test_sync_of_a_folder_the_tree_does_not_know_does_nothing(self):
        frame = self.frame()
        frame.sync_tree(os.path.join(self.folder, "nowhere", "at", "all"))  # no error
        frame.sync_tree("/")
        self.assertIsNone(frame._loaded_iter("/"))


if __name__ == "__main__":
    unittest.main()
