"""Hidden folders in the frame (``ogmkdev_hide``): a folder such as ``vendor`` is not in the tree and not in the lists of files, but it
is in the index, so the words it declares are underlined under the mouse and a click on one goes there (the file hangs loose in the
tree while it is open), the usages of a name are found in its files, and a search for a symbol finds what it declares. Inspect
Project leaves it out, unless the setting ``ogmkdev_inspect_hidden`` or the command Inspect Project and Hidden Folders asks for it.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import os
import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, write

if GTK_AVAILABLE:
    from ogmkdev.frame import things
    from ogmkdev.kit.interact import Place

SHOP = ("<?php\nnamespace App;\n\nuse Lib\\Base;\n\nclass Shop extends Base\n{\n    public function run()\n    {\n"
        "        return $this->needle();\n    }\n}\n")
BASE = ("<?php\nnamespace Lib;\n\nabstract class Base\n{\n    public function needle()\n    {\n        return 1;\n    }\n}\n")
CHILD = "<?php\nnamespace Lib;\n\nclass Child extends Nowhere\n{\n}\n"
EXTENDS = "class Shop extends Base"  # line 6 of Shop.php
HEAD = "root = true\n\n[*]\n"


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class HiddenFolderTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.shop = write(self.folder, "src/Shop.php", SHOP)
        self.base = write(self.folder, "vendor/lib/Base.php", BASE)
        self.child = write(self.folder, "vendor/lib/Child.php", CHILD)
        self.configure()

    def configure(self, hide="vendor", exclude=".git,node_modules", extra=""):
        write(self.folder, ".editorconfig", f"{HEAD}ogmkdev_exclude = {exclude}\nogmkdev_hide = {hide}\n{extra}")

    def tree_names(self, frame):
        """The names of the rows of the Files tool: the project folder and the entries below it."""
        names = []
        root = frame.tree_store.get_iter_first()
        for parent in (None, root):
            child = frame.tree_store.iter_children(parent)
            while child is not None:
                names.append(frame.tree_store[child][0])
                child = frame.tree_store.iter_next(child)
        return names

    def indexed_frame(self):
        frame = self.frame([self.shop])
        self.wait_for_file(frame, self.shop)
        self.wait_for_index(frame, "Lib\\Base", "App\\Shop")
        return frame

    def problem_files(self, frame):
        return [row[3][0] for row in frame.problems_store if isinstance(row[3], tuple)]

    # ------------------------------------------------------------------------------------------ what is shown, what is known

    def test_a_hidden_folder_is_not_in_the_tree_but_its_classes_are_in_the_index(self):
        frame = self.indexed_frame()
        names = self.tree_names(frame)
        self.assertIn("src", names)
        self.assertNotIn("vendor", names)
        self.assertTrue(frame.index.is_hidden(self.base))
        self.assertFalse(frame.index.is_hidden(self.shop))
        self.assertEqual([self.base], [symbol.file for symbol in frame.index.definitions("Base")])

    def test_the_lists_of_the_files_leave_the_hidden_folder_out_but_a_search_for_a_symbol_finds_what_it_declares(self):
        frame = self.indexed_frame()
        candidates = frame._search_candidates()
        files = [candidate.label for candidate in candidates if candidate.category == "file"]
        symbols = [candidate.label for candidate in candidates if candidate.category == "symbol"]
        self.assertIn(os.path.join("src", "Shop.php"), files)
        self.assertEqual([], [name for name in files if name.startswith("vendor")], "a hidden file is not one of the files")
        self.assertIn("Lib\\Base", symbols, "but what it declares is known by name")

    def test_the_overview_of_the_index_says_which_folder_is_hidden(self):
        frame = self.indexed_frame()
        frame.show_index_view()
        rows = {os.path.basename(row.folder): row for row in frame.index_view.shown}
        self.assertTrue(rows["vendor"].hidden)
        self.assertFalse(rows["src"].hidden)
        self.assertFalse(rows["project"].hidden, "the project folder is never hidden")
        self.assertGreater(rows["vendor"].symbols, 0, "it is in the index all the same")

    # ------------------------------------------------------------------------------------------ the mouse goes there

    def test_the_word_of_a_hidden_class_is_a_thing_the_mouse_can_touch_and_its_click_goes_to_the_file(self):
        frame = self.indexed_frame()
        start = EXTENDS.index("Base") + 1
        place = Place(path=self.shop, line=6, column=start + 1, word="Base", text=EXTENDS, word_start=start, word_end=start + 4)
        found = things.definitions_at(lambda: frame.index, frame._markup_enabled, frame)(place)
        self.assertEqual(1, len(found), "the word is underlined while the mouse rests on it")
        self.assertEqual([self.base], [symbol.file for symbol in found[0].symbols])
        self.assertEqual(self.base, found[0].ctrl_click(None).path, "Ctrl+click goes to the declaration in the hidden folder")
        self.assertEqual(["Go to Definition of Base", "Open Definition of Base Beside", "Find Usages of Base"],
                         [label for label, _icon, _action in found[0].context_menu()])

    def test_ctrl_click_on_a_class_of_a_hidden_folder_opens_its_file_and_it_hangs_loose_in_the_tree(self):
        frame = self.indexed_frame()
        self.focus(frame, self.shop)
        frame._follow_click("Base", EXTENDS.index("Base") + 2, EXTENDS)
        self.assertTrue(pump_until(lambda: frame.area.current_path() == self.base, timeout=15),
                        "the click did not open the file of the hidden folder")
        self.assertTrue(pump_until(lambda: "Loose files" in self.tree_names(frame), timeout=10),
                        "a file that the tree does not show hangs loose in it")
        self.assertNotIn("vendor", self.tree_names(frame))

    def test_go_to_definition_by_name_and_find_usages_reach_the_hidden_folder_too(self):
        frame = self.indexed_frame()
        frame._definitions_of("Base")
        self.assertTrue(pump_until(lambda: frame.area.current_path() == self.base, timeout=15))
        frame._usages_of("needle")
        self.assertEqual({self.shop, self.base}, {row[2] for row in frame.search_store}, "its usages are listed as well")

    # ------------------------------------------------------------------------------------------ inspecting it

    def test_inspect_project_leaves_the_hidden_folder_out_by_default(self):
        frame = self.indexed_frame()
        frame.inspect_folder()
        self.assertEqual([], [path for path in self.problem_files(frame) if path.startswith(os.path.join(self.folder, "vendor"))],
                         "the hidden files are not inspected")
        self.assertNotIn("hidden folders included", frame.status.get_text())

    def test_the_setting_lets_inspect_project_look_at_the_hidden_folder_too(self):
        frame = self.indexed_frame()
        self.configure(extra="ogmkdev_inspect_hidden = on\n")
        frame.inspect_folder()
        self.assertIn(self.child, self.problem_files(frame), "Child extends a class nobody knows, and it is in the hidden folder")
        self.assertIn("the hidden folders included", frame.status.get_text())

    def test_the_command_inspects_the_hidden_folder_once_whatever_the_setting_says(self):
        frame = self.indexed_frame()
        frame.inspect_with_hidden()
        self.assertIn(self.child, self.problem_files(frame))
        frame.inspect_folder()
        self.assertNotIn(self.child, self.problem_files(frame), "the next Inspect Project is the setting's again")

    def test_a_problem_of_a_hidden_file_opens_the_file_which_then_hangs_loose(self):
        frame = self.indexed_frame()
        frame.inspect_with_hidden()
        row = next(row for row in frame.problems_store if isinstance(row[3], tuple) and row[3][0] == self.child)
        frame._on_problem_activated(None, frame.problems_store.get_path(row.iter), None)
        self.assertTrue(pump_until(lambda: frame.area.current_path() == self.child, timeout=15))
        self.assertTrue(pump_until(lambda: "Loose files" in self.tree_names(frame), timeout=10))

    def test_the_command_is_in_the_index_menu(self):
        frame = self.indexed_frame()
        entries = [" > ".join((*path, item.label)) for path, item in frame.manage.menus.walk()]
        self.assertIn("Tools > Index > Inspect Project and Hidden Folders", entries)
        self.assertIn("Tools > Index > Inspect Project", entries)

    # ------------------------------------------------------------------------------------------ ignored is not hidden

    def test_what_is_ignored_is_not_known_but_what_is_hidden_is(self):
        self.configure(hide="", exclude=".git,vendor")
        frame = self.frame([self.shop])
        self.wait_for_file(frame, self.shop)
        self.wait_for_index(frame, "App\\Shop")
        self.assertNotIn("Lib\\Base", {symbol.name for symbol in frame.index.symbols}, "ignored: not even indexed")
        self.assertNotIn("vendor", self.tree_names(frame))


if __name__ == "__main__":
    unittest.main()
