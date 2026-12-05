"""The controls of the settings dialog that GTK has no widget for: a list as rows (with the kinds of rows it can have), a few
choices as buttons side by side, and the preview of a TODO style. They know nothing of settings: each is given what it shows and
a function it calls when the person changes it."""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, pump_until

if GTK_AVAILABLE:
    from gi.repository import Gtk

    from ogmkdev.frame.setting_controls import (ListEditor, PairRow, RuleRow, Segmented, StylePreview, TextRow,
                                                icon_button)

REMOVE, UP, DOWN = "Remove this row", "Move this row up", "Move this row down"


def children(widget):
    """The child widgets of a widget, in order."""
    child = widget.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ListEditorTests(unittest.TestCase):
    def editor(self, rows=("a", "b", "c"), **more):
        self.calls = []
        return ListEditor(rows, self.calls.append, **more)

    @staticmethod
    def entries(editor):
        """The entry of each row, in the order of the rows."""
        return [next(children(row.box)) for row in editor._rows]

    @staticmethod
    def shown(editor):
        """The texts of the rows as they stand on the screen, top to bottom (the order of the widgets, not of the list)."""
        return [next(children(box)).get_text() for box in children(editor.rows_box)]

    @staticmethod
    def tips(editor, index):
        """The tooltips of the buttons of a row, left to right."""
        return [widget.get_tooltip_text() for widget in children(editor._rows[index].box) if isinstance(widget, Gtk.Button)]

    @staticmethod
    def press(editor, index, tip):
        """Clicks the button of a row that has this tooltip."""
        for widget in children(editor._rows[index].box):
            if isinstance(widget, Gtk.Button) and widget.get_tooltip_text() == tip:
                widget.emit("clicked")
                return
        raise AssertionError(f"row {index} has no button {tip!r}")

    # ------------------------------------------------------------ the rows

    def test_the_rows_are_shown_in_their_order_and_read_back(self):
        editor = self.editor()
        self.assertEqual((editor.rows(), editor.row_count()), (["a", "b", "c"], 3))
        self.assertEqual(self.shown(editor), ["a", "b", "c"])
        self.assertEqual(self.calls, [], "showing the rows is no change by the person")

    def test_a_list_may_be_empty(self):
        editor = self.editor(rows=())
        self.assertEqual((editor.rows(), editor.row_count()), ([], 0))
        editor.add("x", focus=False)
        self.assertEqual(self.calls, [["x"]])

    def test_typing_in_a_row_reports_all_rows(self):
        editor = self.editor()
        self.entries(editor)[1].set_text("B")
        self.assertEqual(self.calls[-1], ["a", "B", "c"])

    def test_a_blank_row_is_no_value_and_stays_on_show(self):
        editor = self.editor()
        self.entries(editor)[1].set_text("")
        self.assertEqual(self.calls[-1], ["a", "c"])
        self.assertEqual((editor.rows(), editor.row_count()), (["a", "c"], 3), "the empty row waits for its text")
        self.entries(editor)[1].set_text("  ")
        self.assertEqual(editor.rows(), ["a", "c"], "spaces are no text either")

    def test_the_text_of_a_row_is_stripped(self):
        editor = self.editor()
        self.entries(editor)[0].set_text("  padded  ")
        self.assertEqual(self.calls[-1], ["padded", "b", "c"])

    # ------------------------------------------------------------ add and remove

    def test_add_row_appends_an_empty_row_that_is_no_change_until_it_has_text(self):
        editor = self.editor()
        editor.add_button.emit("clicked")
        self.assertEqual((editor.row_count(), editor.rows(), self.calls), (4, ["a", "b", "c"], []))
        self.entries(editor)[3].set_text("d")
        self.assertEqual(self.calls[-1], ["a", "b", "c", "d"])

    def test_a_row_that_is_given_with_text_is_a_change(self):
        editor = self.editor()
        editor.add("d", focus=False)
        self.assertEqual(self.calls, [["a", "b", "c", "d"]])

    def test_the_button_below_the_rows_has_the_words_it_was_given(self):
        editor = self.editor(add_label="Add a folder")
        self.assertEqual(editor.add_button.get_tooltip_text(), "Add a folder")
        labels = [widget.get_label() for widget in walk_labels(editor.add_button)]
        self.assertEqual(labels, ["Add a folder"])
        self.assertEqual(self.editor().add_button.get_tooltip_text(), "Add row")

    def test_the_remove_button_removes_its_row_and_reports_the_rest(self):
        editor = self.editor()
        self.press(editor, 1, REMOVE)
        self.assertEqual((editor.rows(), editor.row_count(), self.shown(editor)), (["a", "c"], 2, ["a", "c"]))
        self.assertEqual(self.calls, [["a", "c"]])
        self.press(editor, 0, REMOVE)
        self.press(editor, 0, REMOVE)
        self.assertEqual((editor.rows(), editor.row_count()), ([], 0), "the last row can go too: nothing is a list")
        self.assertEqual(self.calls[-1], [])

    def test_the_remove_button_has_the_words_it_was_given(self):
        editor = self.editor(remove_tip="Forget this folder")
        self.assertEqual(self.tips(editor, 0), ["Forget this folder"])

    def test_a_row_that_is_gone_is_not_removed_twice(self):
        editor = self.editor()
        row = editor._rows[0]
        editor.remove(row)
        editor.remove(row)
        self.assertEqual((editor.rows(), self.calls), (["b", "c"], [["b", "c"]]))

    # ------------------------------------------------------------ the order

    def test_a_list_whose_order_does_not_matter_has_no_buttons_to_move_a_row(self):
        self.assertEqual(self.tips(self.editor(), 0), [REMOVE])
        self.assertEqual(self.tips(self.editor(ordered=True), 0), [UP, DOWN, REMOVE])

    def test_a_row_moves_up_and_down_and_the_rows_on_show_follow(self):
        editor = self.editor(ordered=True)
        self.press(editor, 2, UP)
        self.assertEqual((editor.rows(), self.shown(editor)), (["a", "c", "b"], ["a", "c", "b"]))
        self.assertEqual(self.calls[-1], ["a", "c", "b"])
        self.press(editor, 1, UP)
        self.assertEqual((editor.rows(), self.shown(editor)), (["c", "a", "b"], ["c", "a", "b"]), "up to the very top")
        self.press(editor, 0, DOWN)
        self.assertEqual((editor.rows(), self.shown(editor)), (["a", "c", "b"], ["a", "c", "b"]))
        self.press(editor, 1, DOWN)
        self.assertEqual((editor.rows(), self.shown(editor)), (["a", "b", "c"], ["a", "b", "c"]), "down to the very bottom")

    def test_the_first_row_does_not_move_up_and_the_last_one_not_down(self):
        editor = self.editor(ordered=True)
        self.press(editor, 0, UP)
        self.press(editor, 2, DOWN)
        self.assertEqual((editor.rows(), self.shown(editor), self.calls), (["a", "b", "c"], ["a", "b", "c"], []),
                         "nothing moved, so nothing changed")

    def test_a_moved_row_keeps_working(self):
        editor = self.editor(ordered=True)
        self.press(editor, 0, DOWN)   # b, a, c
        self.press(editor, 1, REMOVE)  # the row that was first: its button still removes it
        self.assertEqual((editor.rows(), self.shown(editor)), (["b", "c"], ["b", "c"]))

    # ------------------------------------------------------------ Enter and set_rows

    def test_enter_goes_to_the_next_row_and_below_the_last_one_to_a_new_row(self):
        editor = self.editor()
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_child(editor)
        entries = self.entries(editor)

        def has_the_cursor(entry):  # the focus of an entry is the text widget inside it
            focus = window.get_focus()
            return focus is entry or (focus is not None and focus.is_ancestor(entry))

        entries[0].emit("activate")
        self.assertTrue(has_the_cursor(entries[1]), "the cursor goes on to the next row")
        self.assertEqual(editor.row_count(), 3)
        entries[2].emit("activate")
        self.assertEqual(editor.row_count(), 4, "below the last row that has text there is a new one")
        self.assertTrue(has_the_cursor(self.entries(editor)[3]), "and the cursor is in it")
        self.assertEqual(self.calls, [], "and an empty row is no change")
        self.entries(editor)[3].emit("activate")
        self.assertEqual(editor.row_count(), 4, "an empty row gets no row after it")

    def test_set_rows_puts_rows_in_without_a_change_and_does_not_rebuild_the_rows_it_has(self):
        editor = self.editor()
        first = editor._rows[0]
        editor.set_rows(["a", "b", "c"])
        self.assertIs(editor._rows[0], first, "the same rows: nothing is rebuilt (a row being typed in keeps its place)")
        editor.set_rows(["x", "y"])
        self.assertEqual((editor.rows(), editor.row_count(), self.shown(editor), self.calls), (["x", "y"], 2, ["x", "y"], []))
        editor.set_rows([])
        self.assertEqual((editor.rows(), editor.row_count(), self.shown(editor)), ([], 0, []))

    def test_an_empty_row_the_person_is_about_to_fill_stays_when_the_rows_are_set_again(self):
        editor = self.editor()
        editor.add("", focus=False)
        editor.set_rows(["a", "b", "c"])
        self.assertEqual(editor.row_count(), 4)


def walk_labels(widget):
    """The labels in a widget (the words of a button that has an icon too)."""
    queue = [widget]
    while queue:
        item = queue.pop(0)
        if isinstance(item, Gtk.Label):
            yield item
        queue.extend(children(item))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class RowKindTests(unittest.TestCase):
    """What the kinds of rows make of a text, and what text they give back."""

    def test_a_text_row_is_a_line_of_text(self):
        changed = []
        parts = TextRow("folder name").build(" tests ", lambda: changed.append(1))
        self.assertEqual((parts.text(), parts.entry.get_placeholder_text()), ("tests", "folder name"))
        parts.entry.set_text("spec")
        self.assertEqual((parts.text(), bool(changed)), ("spec", True))
        parts.entry.set_text("   ")
        self.assertEqual(parts.text(), "", "blank is no value")

    # ---------------------------------------------------------------- a name and a role

    @staticmethod
    def rule_kind():
        return RuleRow(("source", "test", "none"), lambda role: role.upper(), "name")

    def test_a_rule_row_is_a_name_and_a_role(self):
        changed = []
        parts = self.rule_kind().build("web=test", lambda: changed.append(1))
        entry, dropdown = parts.widgets
        self.assertEqual((entry.get_text(), dropdown.get_selected(), parts.text()), ("web", 1, "web=test"))
        self.assertEqual(dropdown.get_selected_item().get_string(), "TEST", "the roles are worded by the function given")
        self.assertEqual((entry.get_placeholder_text(), parts.entry), ("name", entry))
        dropdown.set_selected(2)
        self.assertEqual((parts.text(), len(changed)), ("web=none", 1))
        entry.set_text("docs")
        self.assertEqual(parts.text(), "docs=none")

    def test_a_rule_without_a_role_has_the_first_role(self):
        self.assertEqual(self.rule_kind().build("web", lambda: None).text(), "web=source")

    def test_a_name_with_an_equals_sign_keeps_it_in_front_of_the_role(self):
        self.assertEqual(self.rule_kind().build("a=b=test", lambda: None).text(), "a=b=test")

    def test_a_rule_whose_name_is_blank_is_no_value(self):
        self.assertEqual(self.rule_kind().build("=test", lambda: None).text(), "")
        self.assertEqual(self.rule_kind().build("", lambda: None).text(), "")

    def test_a_role_the_list_does_not_know_survives_the_dialog(self):
        parts = self.rule_kind().build("old=legacy", lambda: None)
        dropdown = parts.widgets[1]
        self.assertEqual(dropdown.get_model().get_n_items(), 4, "the three roles and the one a hand-written file has")
        self.assertEqual(parts.text(), "old=legacy")
        dropdown.set_selected(0)
        self.assertEqual(parts.text(), "old=source")

    def test_the_drop_downs_of_the_rows_are_as_wide_as_the_widest(self):
        kind = RuleRow(("source", "a-role-with-a-very-long-name"), str)
        short = kind.build("a=source", lambda: None).widgets[1]
        wide = kind.build("b=a-role-with-a-very-long-name", lambda: None).widgets[1]
        window = Gtk.Window()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(short)
        box.append(wide)
        window.set_child(box)
        window.present()
        self.addCleanup(window.destroy)
        self.assertTrue(pump_until(lambda: short.get_width() > 0 and wide.get_width() > 0, timeout=10))
        self.assertEqual(short.get_width(), wide.get_width())

    # ---------------------------------------------------------------- a keyword and a priority

    def test_a_pair_row_is_a_keyword_and_a_priority(self):
        changed = []
        parts = PairRow("keyword").build("TODO:3", lambda: changed.append(1))
        entry, spin = parts.widgets
        self.assertEqual((entry.get_text(), spin.get_value(), parts.text()), ("TODO", 3.0, "TODO:3"))
        self.assertEqual((entry.get_placeholder_text(), parts.entry), ("keyword", entry))
        spin.set_value(7)
        self.assertEqual((parts.text(), len(changed)), ("TODO:7", 1))
        entry.set_text("NEXT")
        self.assertEqual(parts.text(), "NEXT:7")

    def test_a_pair_without_a_priority_has_the_most_urgent_and_one_without_a_keyword_is_no_value(self):
        self.assertEqual(PairRow().build("NEW", lambda: None).text(), "NEW:1")
        self.assertEqual(PairRow().build("NEW:x", lambda: None).text(), "NEW:1")
        self.assertEqual(PairRow().build(":3", lambda: None).text(), "")

    def test_the_priority_of_a_pair_is_not_more_than_the_maximum(self):
        self.assertEqual(PairRow(maximum=5).build("X:9", lambda: None).text(), "X:5")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SegmentedTests(unittest.TestCase):
    def make(self, selected="b"):
        self.chosen = []
        return Segmented(["a", "b", "c"], selected, self.chosen.append, {"a": "Alpha"})

    def test_it_shows_a_button_for_each_choice_with_its_words_and_the_chosen_one_down(self):
        control = self.make()
        self.assertEqual([button.get_label() for button in control.buttons], ["Alpha", "b", "c"])
        self.assertEqual([button.get_active() for button in control.buttons], [False, True, False])
        self.assertEqual((control.get_selected(), control.selected()), (1, "b"))
        self.assertEqual(self.chosen, [], "showing the choice is no change")
        self.assertTrue(control.has_css_class("ogmkdev-segmented") and control.has_css_class("linked"))

    def test_a_click_chooses_and_reports_the_choice_once(self):
        control = self.make()
        control.buttons[2].emit("clicked")
        self.assertEqual((self.chosen, control.selected()), (["c"], "c"))
        self.assertEqual([button.get_active() for button in control.buttons], [False, False, True], "the others are up again")

    def test_a_click_on_the_chosen_button_changes_nothing(self):
        control = self.make()
        control.buttons[1].emit("clicked")
        self.assertEqual((self.chosen, control.selected(), control.buttons[1].get_active()), ([], "b", True))

    def test_select_puts_a_choice_down_without_reporting_it(self):
        control = self.make()
        control.select("c")
        self.assertEqual((control.selected(), self.chosen), ("c", []))
        control.select("nothing offered")
        self.assertEqual(control.selected(), "c")

    def test_it_answers_like_a_drop_down(self):
        control = self.make()
        control.set_selected(0)
        self.assertEqual((control.get_selected(), control.selected(), self.chosen), (0, "a", ["a"]))
        control.set_selected(9)
        control.set_selected(-1)
        self.assertEqual((control.get_selected(), self.chosen), (0, ["a"]), "a position that is not there is ignored")

    def test_a_choice_that_is_not_offered_is_replaced_by_the_first(self):
        control = Segmented(["a", "b"], "elsewhere", lambda choice: None)
        self.assertEqual(control.selected(), "a")

    def test_without_choices_nothing_is_chosen(self):
        control = Segmented([], "", lambda choice: None)
        self.assertEqual((control.get_selected(), control.selected()), (Gtk.INVALID_LIST_POSITION, ""))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class StylePreviewTests(unittest.TestCase):
    def test_it_shows_the_keyword_with_the_colours_and_the_flags(self):
        preview = StylePreview("FIXME")
        markup = preview.show_style("#FFFFFF", "#CF222E", True, False, True, False)
        self.assertEqual(preview.markup, markup)
        for part in ('foreground="#FFFFFF"', 'background="#CF222E"', 'weight="bold"', 'underline="single"', "FIXME"):
            self.assertIn(part, markup)
        for absent in ("italic", "strikethrough"):
            self.assertNotIn(absent, markup)
        self.assertIn("FIXME", preview.label.get_text(), "the label took the markup and shows the words")

    def test_italic_and_strikethrough_are_flags_of_their_own(self):
        preview = StylePreview("NOTE")
        markup = preview.show_style("#000000", "#A5D6FF", False, True, False, True)
        self.assertIn('style="italic"', markup)
        self.assertIn('strikethrough="true"', markup)
        for absent in ("weight", "underline"):
            self.assertNotIn(absent, markup)

    def test_it_follows_a_new_style(self):
        preview = StylePreview("TODO")
        before = preview.show_style("#000000", "#FFFFFF", False, False, False, False)
        after = preview.show_style("#112233", "#445566", False, False, False, False)
        self.assertNotEqual(before, after)
        self.assertIn('foreground="#112233"', preview.markup)

    def test_the_sample_is_escaped_so_it_cannot_break_the_markup(self):
        preview = StylePreview("<b>&")
        self.assertIn("&lt;b&gt;&amp;", preview.markup)
        self.assertIn("<b>&", preview.label.get_text())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class IconButtonTests(unittest.TestCase):
    def test_an_icon_button_is_flat_and_has_its_tip(self):
        button = icon_button("list-add-symbolic", "Add")
        self.assertTrue(button.has_css_class("flat"))
        self.assertEqual(button.get_tooltip_text(), "Add")


if __name__ == "__main__":
    unittest.main()
