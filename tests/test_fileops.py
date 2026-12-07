"""Renaming and moving files and folders on the disk (``ogmkdev/fileops.py``), and the local history that goes with a file.

Every refusal is a ValueError with a reason in words, nothing is ever overwritten, and nothing changes when a check fails. A file that is
renamed or moved keeps its local history: the revisions of the old path belong to the new one.

Needs no GTK.
"""

import os
import tempfile
import unittest

from ogmkdev import fileops
from ogmkdev.history import LocalHistory


class FileOpsCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = os.path.realpath(holder.name)

    def make(self, relative, text="x\n"):
        path = os.path.join(self.root, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def folder(self, relative):
        path = os.path.join(self.root, *relative.split("/"))
        os.makedirs(path, exist_ok=True)
        return path


class NameTests(FileOpsCase):
    def test_a_good_name_has_no_problem(self):
        self.make("Cart.php")
        self.assertIsNone(fileops.check_name(self.root, "Basket.php", "Cart.php"))
        self.assertIsNone(fileops.check_name(self.root, "  Basket.php  ", "Cart.php"), "the blanks around a name do not count")

    def test_an_empty_name_and_the_dots_are_no_names(self):
        self.assertEqual("the name is empty", fileops.check_name(self.root, "   ", "a"))
        self.assertEqual("'.' is no name", fileops.check_name(self.root, ".", "a"))
        self.assertEqual("'..' is no name", fileops.check_name(self.root, "..", "a"))

    def test_a_name_with_a_slash_says_where_to_move_it_instead(self):
        for name in ("a/b", "a\\b", "/etc/passwd", "../x"):
            problem = fileops.check_name(self.root, name, "a")
            self.assertIn("Move...", problem, name)

    def test_control_characters_and_a_name_that_is_too_long_are_refused(self):
        self.assertIn("control characters", fileops.check_name(self.root, "a\tb", "a"))
        self.assertIn("control characters", fileops.check_name(self.root, "a\nb", "a"))
        self.assertIn("too long", fileops.check_name(self.root, "x" * 256, "a"))
        self.assertIn("too long", fileops.check_name(self.root, "ä" * 128, "a"), "the limit is in bytes, not in characters")
        self.assertIsNone(fileops.check_name(self.root, "x" * 255, "a"))

    def test_the_name_it_has_and_a_name_that_exists_are_refused(self):
        self.make("a.txt")
        self.make("b.txt")
        self.assertEqual("that is its name already", fileops.check_name(self.root, "a.txt", "a.txt"))
        self.assertEqual("b.txt exists already", fileops.check_name(self.root, "b.txt", "a.txt"))
        self.folder("docs")
        self.assertEqual("docs exists already", fileops.check_name(self.root, "docs", "a.txt"), "a folder is in the way too")

    def test_a_broken_link_is_in_the_way_too(self):
        self.make("a.txt")
        os.symlink(os.path.join(self.root, "nowhere"), os.path.join(self.root, "link"))
        self.assertEqual("link exists already", fileops.check_name(self.root, "link", "a.txt"))


class RenameTests(FileOpsCase):
    def test_a_file_is_renamed_where_it_is(self):
        path = self.make("src/Cart.php", "<?php\n")
        renamed = fileops.rename(path, "Basket.php")
        self.assertEqual(os.path.join(self.root, "src", "Basket.php"), renamed)
        self.assertFalse(os.path.exists(path))
        with open(renamed, encoding="utf-8") as handle:
            self.assertEqual("<?php\n", handle.read(), "the content is as it was")

    def test_a_folder_is_renamed_with_everything_in_it(self):
        self.make("src/a/one.txt", "1")
        self.make("src/a/deep/two.txt", "2")
        renamed = fileops.rename(os.path.join(self.root, "src", "a"), "b")
        self.assertEqual(os.path.join(self.root, "src", "b"), renamed)
        self.assertTrue(os.path.isfile(os.path.join(renamed, "one.txt")))
        self.assertTrue(os.path.isfile(os.path.join(renamed, "deep", "two.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "a")))

    def test_nothing_is_overwritten(self):
        first = self.make("a.txt", "first")
        second = self.make("b.txt", "second")
        with self.assertRaisesRegex(ValueError, "b.txt exists already"):
            fileops.rename(first, "b.txt")
        with open(second, encoding="utf-8") as handle:
            self.assertEqual("second", handle.read())
        with open(first, encoding="utf-8") as handle:
            self.assertEqual("first", handle.read())

    def test_an_entry_that_is_gone_is_said_so(self):
        with self.assertRaisesRegex(ValueError, "gone.txt is not there any more"):
            fileops.rename(os.path.join(self.root, "gone.txt"), "x.txt")

    def test_a_bad_name_changes_nothing(self):
        path = self.make("a.txt")
        for name in ("", "..", "x/y"):
            with self.assertRaises(ValueError):
                fileops.rename(path, name)
        self.assertTrue(os.path.isfile(path))

    def test_the_blanks_around_the_name_are_dropped(self):
        path = self.make("a.txt")
        self.assertEqual(os.path.join(self.root, "b.txt"), fileops.rename(path, " b.txt "))

    def test_a_link_is_renamed_as_the_link_it_is(self):
        target = self.make("real.txt")
        link = os.path.join(self.root, "link.txt")
        os.symlink(target, link)
        renamed = fileops.rename(link, "alias.txt")
        self.assertTrue(os.path.islink(renamed))
        self.assertTrue(os.path.isfile(target))

    def test_a_file_may_change_the_case_of_its_name(self):
        path = self.make("a.txt")
        renamed = fileops.rename(path, "A.txt")
        self.assertIn("A.txt", os.listdir(self.root))
        self.assertEqual(os.path.join(self.root, "A.txt"), renamed)


class MoveTests(FileOpsCase):
    def test_a_file_moves_into_a_folder_under_its_name(self):
        path = self.make("Cart.php", "<?php\n")
        target = self.folder("src/shop")
        moved = fileops.move(path, target)
        self.assertEqual(os.path.join(target, "Cart.php"), moved)
        self.assertFalse(os.path.exists(path))
        with open(moved, encoding="utf-8") as handle:
            self.assertEqual("<?php\n", handle.read())

    def test_a_folder_moves_with_everything_in_it(self):
        self.make("old/a/one.txt", "1")
        self.make("old/a/deep/two.txt", "2")
        target = self.folder("new")
        moved = fileops.move(os.path.join(self.root, "old", "a"), target)
        self.assertEqual(os.path.join(target, "a"), moved)
        self.assertTrue(os.path.isfile(os.path.join(moved, "deep", "two.txt")))
        self.assertTrue(os.path.isdir(os.path.join(self.root, "old")), "the folder it came from stays")
        self.assertFalse(os.path.exists(os.path.join(self.root, "old", "a")))

    def test_a_folder_cannot_go_into_itself_or_into_a_folder_below_it(self):
        self.make("a/b/c.txt")
        inside = os.path.join(self.root, "a", "b")
        folder = os.path.join(self.root, "a")
        for destination in (folder, inside):
            self.assertIn("cannot be moved into itself", fileops.check_move(folder, destination))
        with self.assertRaisesRegex(ValueError, "into itself"):
            fileops.move(folder, inside)
        self.assertTrue(os.path.isfile(os.path.join(inside, "c.txt")), "nothing changed")

    def test_a_folder_that_has_a_sibling_of_a_similar_name_may_move_next_to_it(self):
        self.folder("abc")
        self.folder("ab")
        moved = fileops.move(os.path.join(self.root, "ab"), os.path.join(self.root, "abc"))
        self.assertEqual(os.path.join(self.root, "abc", "ab"), moved, "'abc' is not below 'ab', whatever the first letters say")

    def test_a_folder_cannot_go_below_itself_by_a_link(self):
        self.folder("a/b")
        os.symlink(os.path.join(self.root, "a", "b"), os.path.join(self.root, "shortcut"))
        self.assertIn("into itself", fileops.check_move(os.path.join(self.root, "a"), os.path.join(self.root, "shortcut")))

    def test_it_is_refused_where_the_entry_is_already(self):
        path = self.make("src/a.txt")
        self.assertEqual("a.txt is in that folder already", fileops.check_move(path, os.path.join(self.root, "src")))

    def test_it_is_refused_when_the_name_is_taken_there(self):
        path = self.make("a.txt", "mine")
        other = self.make("target/a.txt", "theirs")
        with self.assertRaisesRegex(ValueError, "a.txt exists already in"):
            fileops.move(path, os.path.join(self.root, "target"))
        with open(other, encoding="utf-8") as handle:
            self.assertEqual("theirs", handle.read(), "nothing is overwritten")
        self.assertTrue(os.path.isfile(path))

    def test_the_target_must_be_a_folder_that_exists(self):
        path = self.make("a.txt")
        self.assertIn("is no folder", fileops.check_move(path, os.path.join(self.root, "nowhere")))
        other = self.make("b.txt")
        self.assertIn("is no folder", fileops.check_move(path, other))

    def test_an_entry_that_is_gone_is_said_so(self):
        target = self.folder("t")
        self.assertIn("is not there any more", fileops.check_move(os.path.join(self.root, "gone"), target))

    def test_a_move_to_another_file_system_copies_and_removes(self):
        path = self.make("a.txt", "abc")
        target = self.folder("t")
        real_rename = os.rename

        def across(source, destination):
            raise OSError(18, "Invalid cross-device link")  # EXDEV

        os.rename = across
        try:
            moved = fileops.move(path, target)
        finally:
            os.rename = real_rename
        self.assertEqual(os.path.join(target, "a.txt"), moved)
        self.assertFalse(os.path.exists(path))
        with open(moved, encoding="utf-8") as handle:
            self.assertEqual("abc", handle.read())

    def test_another_failure_of_the_disk_is_a_reason_in_words(self):
        path = self.make("a.txt")
        target = self.folder("t")
        real_rename = os.rename

        def refused(source, destination):
            raise PermissionError(13, "Permission denied")

        os.rename = refused
        try:
            with self.assertRaisesRegex(ValueError, "not moved: Permission denied"):
                fileops.move(path, target)
        finally:
            os.rename = real_rename
        self.assertTrue(os.path.isfile(path))


class PathTests(unittest.TestCase):
    def test_relocate_follows_an_entry_to_its_new_place(self):
        self.assertEqual("/p/new", fileops.relocate("/p/old", "/p/old", "/p/new"))
        self.assertEqual("/p/new/a/b.txt", fileops.relocate("/p/old/a/b.txt", "/p/old", "/p/new"))
        self.assertEqual("/p/older/a", fileops.relocate("/p/older/a", "/p/old", "/p/new"), "'older' is not below 'old'")
        self.assertEqual("/q/x", fileops.relocate("/q/x", "/p/old", "/p/new"))

    def test_is_below_tells_a_folder_from_a_longer_name(self):
        self.assertTrue(fileops.is_below("/p/old", "/p/old"))
        self.assertTrue(fileops.is_below("/p/old/a", "/p/old"))
        self.assertFalse(fileops.is_below("/p/older", "/p/old"))
        self.assertFalse(fileops.is_below("/p", "/p/old"))


class HistoryFollowsTests(FileOpsCase):
    def setUp(self):
        super().setUp()
        self.history = LocalHistory(os.path.join(self.root, "history-store"))

    def texts(self, path):
        return [self.history.content(revision) for revision in reversed(self.history.revisions(path))]

    def test_a_renamed_file_keeps_its_history(self):
        old = os.path.join(self.root, "a.txt")
        new = os.path.join(self.root, "b.txt")
        self.history.snapshot(old, "one", "opened")
        self.history.snapshot(old, "two", "save")
        self.assertTrue(self.history.move(old, new))
        self.assertEqual(["one", "two"], self.texts(new))
        self.assertEqual([], self.history.revisions(old), "the old path has none any more")

    def test_a_file_without_history_moves_nothing(self):
        self.assertFalse(self.history.move(os.path.join(self.root, "a"), os.path.join(self.root, "b")))
        self.assertFalse(self.history.move(os.path.join(self.root, "a"), os.path.join(self.root, "a")))

    def test_the_history_of_a_name_that_was_used_before_is_joined(self):
        old = os.path.join(self.root, "a.txt")
        new = os.path.join(self.root, "b.txt")
        self.history.snapshot(new, "earlier b", "save")
        self.history.snapshot(old, "a one", "save")
        self.history.snapshot(old, "a two", "save")
        self.assertTrue(self.history.move(old, new))
        self.assertEqual(["earlier b", "a one", "a two"], self.texts(new), "in the order of the times")
        self.assertEqual([], self.history.revisions(old))

    def test_a_snapshot_after_the_move_continues_the_history(self):
        old = os.path.join(self.root, "a.txt")
        new = os.path.join(self.root, "b.txt")
        self.history.snapshot(old, "one", "save")
        self.history.move(old, new)
        self.assertIsNone(self.history.snapshot(new, "one", "opened"), "the latest revision is the same text: nothing is kept twice")
        self.assertIsNotNone(self.history.snapshot(new, "three", "save"))
        self.assertEqual(["one", "three"], self.texts(new))

    def test_relocate_moves_the_histories_of_the_files_of_a_folder(self):
        old = os.path.join(self.root, "src")
        new = os.path.join(self.root, "lib")
        for name in ("a.php", os.path.join("deep", "b.php"), "c.php"):
            self.make(f"lib/{name.replace(os.sep, '/')}", "now")
        self.history.snapshot(os.path.join(old, "a.php"), "a was", "save")
        self.history.snapshot(os.path.join(old, "deep", "b.php"), "b was", "save")
        self.assertEqual(2, self.history.relocate(old, new))
        self.assertEqual(["a was"], self.texts(os.path.join(new, "a.php")))
        self.assertEqual(["b was"], self.texts(os.path.join(new, "deep", "b.php")))
        self.assertEqual([], self.history.revisions(os.path.join(new, "c.php")))
        self.assertEqual([], self.history.revisions(os.path.join(old, "a.php")))

    def test_relocate_of_a_file_moves_its_history(self):
        old = os.path.join(self.root, "a.txt")
        new = self.make("b.txt")
        self.history.snapshot(old, "was", "save")
        self.assertEqual(1, self.history.relocate(old, new))
        self.assertEqual(["was"], self.texts(new))

    def test_relocate_leaves_the_big_folders_alone(self):
        old = os.path.join(self.root, "src")
        new = os.path.join(self.root, "lib")
        self.make("lib/node_modules/pkg/index.js", "x")
        self.history.snapshot(os.path.join(old, "node_modules", "pkg", "index.js"), "was", "save")
        self.assertEqual(0, self.history.relocate(old, new), "the folders that nothing of the person is in are not walked")


if __name__ == "__main__":
    unittest.main()
