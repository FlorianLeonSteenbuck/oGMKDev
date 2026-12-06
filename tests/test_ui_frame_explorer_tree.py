"""The tree element of the explorer (``ExplorerTree``): rows with an icon and a name, a word, and a check mark, which the explorer of the
folders (File Tree in the settings) and the Staging tab fill with rows of their own. The element knows nothing of what its rows are.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON

if GTK_AVAILABLE:
    from ogmkdev.frame.explorer_tree import (BOLD, COLOUR, EDITABLE, FOLDER_HEADINGS, KEY, NAME, NORMAL, ROLE, ROLE_COLOUR, SHOWN, STRIKE,
                                             WEIGHT, ExplorerTree, blank)


def row(name, key, word="", shown=False, editable=False):
    cells = blank(name, key, "folder-symbolic")
    cells[ROLE], cells[SHOWN], cells[EDITABLE] = word, shown, editable
    return cells


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ExplorerTreeTests(unittest.TestCase):
    def setUp(self):
        self.toggled, self.expanded, self.selected = [], [], []
        self.element = ExplorerTree(on_toggled=lambda iterator: self.toggled.append(self.element.store[iterator][KEY]),
                                    on_expanded=lambda iterator: self.expanded.append(self.element.store[iterator][KEY]),
                                    on_selected=lambda: self.selected.append(self.element.selected_key()))
        self.top = self.element.append(None, row("web", "web", "source", True, True))
        self.element.append(self.top, row("static", "web/static", "assets", True, True))
        self.other = self.element.append(None, row("docs", "docs", "none", False, False))

    def test_a_blank_row_has_the_ten_cells_and_says_nothing(self):
        cells = blank("name", "key", "icon")
        self.assertEqual(10, len(cells))
        self.assertEqual(("name", "key", "icon", None, "", None, False, False, False, NORMAL),
                         (cells[0], cells[1], cells[2], cells[COLOUR], cells[ROLE], cells[ROLE_COLOUR], cells[SHOWN], cells[EDITABLE],
                          cells[STRIKE], cells[WEIGHT]))
        self.assertEqual(blank(), ["", "", "", None, "", None, False, False, False, NORMAL])

    def test_the_three_columns_have_the_headings_they_were_given(self):
        self.assertEqual(list(FOLDER_HEADINGS), [column.get_title() for column in self.element.tree.get_columns()])
        named = ExplorerTree(("Machine", "State", "Running"))
        self.assertEqual(["Machine", "State", "Running"], [column.get_title() for column in named.tree.get_columns()])

    def test_a_row_is_found_by_its_key_and_what_is_not_there_is_none(self):
        found = self.element.find("web/static")
        self.assertEqual("static", self.element.store[found][NAME])
        self.assertIsNone(self.element.find("nothing"))
        self.element.clear()
        self.assertIsNone(self.element.find("web"))

    def test_show_row_opens_the_rows_above_it_and_selects_it(self):
        self.assertEqual("", self.element.selected_key())
        self.element.show_row(self.element.find("web/static"))
        self.assertEqual("web/static", self.element.selected_key())
        self.assertTrue(self.element.tree.row_expanded(self.element.store.get_path(self.top)))
        self.assertIn("web/static", self.selected, "the selection was told")

    def test_a_click_on_the_check_mark_tells_the_row(self):
        toggle = self.element.tree.get_column(2).get_cells()[0]
        toggle.emit("toggled", self.element.store.get_path(self.element.find("web/static")).to_string())
        self.assertEqual(["web/static"], self.toggled)

    def test_opening_a_row_tells_it(self):
        self.element.tree.expand_row(self.element.store.get_path(self.top), False)
        self.assertEqual(["web"], self.expanded)

    def test_a_row_that_cannot_be_clicked_has_its_check_mark_dimmed_and_with_quiet_none(self):
        quiet = ExplorerTree(quiet=True)
        for element in (self.element, quiet):
            element.append(None, row("a", "a", shown=True, editable=True))
            element.append(None, row("b", "b", shown=True, editable=False))
        for element, drawn_for_b in ((self.element, True), (quiet, False)):
            column = element.tree.get_column(2)
            renderer = column.get_cells()[0]
            column.cell_set_cell_data(element.store, element.find("a"), False, False)
            self.assertEqual((True, True), (renderer.get_property("visible"), renderer.get_property("sensitive")))
            column.cell_set_cell_data(element.store, element.find("b"), False, False)
            self.assertEqual((drawn_for_b, False), (renderer.get_property("visible"), renderer.get_property("sensitive")))
            self.assertTrue(renderer.get_property("active"), "it still shows what it shows")

    def test_restyle_gives_every_row_the_cells_the_tool_makes_for_it_and_leaves_the_rest(self):
        self.element.show_row(self.element.find("web/static"))

        def facts(iterator):
            key = self.element.store[iterator][KEY]
            if key == "docs":
                return None  # this one stays as it is
            return ["#FF0000", f"was {key}", "#00FF00", False, False, True, BOLD]

        self.element.restyle(facts)
        static, docs = self.element.store[self.element.find("web/static")], self.element.store[self.element.find("docs")]
        self.assertEqual(("#FF0000", "was web/static", "#00FF00", False, False, True, BOLD),
                         tuple(static[column] for column in (COLOUR, ROLE, ROLE_COLOUR, SHOWN, EDITABLE, STRIKE, WEIGHT)))
        self.assertEqual(("static", "web/static"), (static[NAME], static[KEY]), "the name and the key are not touched")
        self.assertEqual(("none", False, False), (docs[ROLE], docs[SHOWN], docs[EDITABLE]), "a row it answers None for stays")
        self.assertEqual("web/static", self.element.selected_key(), "the rows stay selected")
        self.assertTrue(self.element.tree.row_expanded(self.element.store.get_path(self.top)), "and open")


if __name__ == "__main__":
    unittest.main()
