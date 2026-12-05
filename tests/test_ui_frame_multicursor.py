"""Several carets and several selections in the Howl editors of the frame, driven the way a user drives them: Edit > Multiple
Cursors (the actions of the menu), their keys, and the keys that type, delete and break lines at every caret.

The status of the focused editor tells how many carets there are (``carets``) and whether column mode is on; the status bar
shows both while they are on. The Howl side of all this has its own specs (howl/spec/ui/multi_cursor_spec.moon); these tests
prove that the frame's menu, its accelerators and the real key presses reach it.

Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are skipped.
"""

import shutil
import unittest

from ogmkdev.frame.menus import MENUS, Group
from tests.frame_support import FrameTestCase, GTK_AVAILABLE, SKIP_REASON, pump_until, send_keys, write

if GTK_AVAILABLE:
    from gi.repository import Gtk

MULTIPLE_CURSORS = {
    "select-next-occurrence": ("Select Next Occurrence", "<Control><Alt>j"),
    "select-all-occurrences": ("Select All Occurrences", "<Control><Shift><Alt>j"),
    "add-caret-above": ("Add Caret Above", "<Control><Alt>Up"),
    "add-caret-below": ("Add Caret Below", "<Control><Alt>Down"),
    "split-selection-into-lines": ("Split Selection into Lines", "<Shift><Alt>i"),
    "toggle-column-mode": ("Column Selection Mode", ""),
}


class MultipleCursorsMenuTests(unittest.TestCase):
    """The menu table needs no GTK."""

    def test_the_edit_menu_has_a_submenu_for_the_carets(self):
        edit = dict(MENUS)["Edit"]
        group = [entry for entry in edit if isinstance(entry, Group) and entry.label == "Multiple Cursors"]
        self.assertEqual(1, len(group))
        found = {action: (label, accelerator) for label, action, accelerator, _target in group[0].entries}
        self.assertEqual(MULTIPLE_CURSORS, found)

    def test_every_entry_runs_a_command_of_the_editor(self):
        edit = dict(MENUS)["Edit"]
        group = [entry for entry in edit if isinstance(entry, Group) and entry.label == "Multiple Cursors"][0]
        for _label, action, _accelerator, target in group.entries:
            with self.subTest(action=action):
                self.assertEqual(f"howl:editor-{action}", target)


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class MulticursorTests(FrameTestCase):
    def open_text(self, text, name="notes.txt"):
        path = write(self.folder, name, text)
        frame = self.frame([path])
        self.focus(frame, path)
        pump_until(lambda: False, timeout=0.5)
        return frame, path

    def carets(self, frame):
        return (frame.editors.status() or {}).get("carets")

    def wait_for_carets(self, frame, count):
        self.assertTrue(pump_until(lambda: self.carets(frame) == count, timeout=5),
                        f"{count} carets expected, the editor has {self.carets(frame)}")

    def act(self, frame, name):
        """The menu entry: its action runs its command in the focused editor."""
        action = frame.lookup_action(name)
        self.assertIsNotNone(action, f"no action {name}")
        action.activate(None)
        pump_until(lambda: False, timeout=0.3)

    def goto(self, frame, line, column=1):
        frame.editors.command(f"cursor-goto-line {line}:{column}")
        pump_until(lambda: False, timeout=0.3)

    def text_is(self, frame, path, expected):
        self.assertTrue(pump_until(lambda: frame.editors.text(path) == expected, timeout=5),
                        f"the text is {frame.editors.text(path)!r}, not {expected!r}")

    # ------------------------------------------------------------------------------------------ the entries

    def test_the_actions_and_accelerators_of_the_entries_are_there(self):
        frame, _path = self.open_text("alpha\n")
        for action, (_label, accelerator) in MULTIPLE_CURSORS.items():
            with self.subTest(action=action):
                self.assertIsNotNone(frame.lookup_action(action))
                # GTK writes the modifiers in its own order: compare what the strings mean
                found = [Gtk.accelerator_parse(text)[1:] for text in self.app.get_accels_for_action(f"win.{action}")]
                self.assertEqual([Gtk.accelerator_parse(accelerator)[1:]] if accelerator else [], found)

    def test_select_next_occurrence_adds_one_selection_at_a_time(self):
        frame, path = self.open_text("alpha beta alpha\nalpha gamma\n")
        self.assertEqual(1, self.carets(frame))
        send_keys(frame, "ctrl+alt+j")  # the word at the cursor is selected first: still one caret
        self.assertTrue(pump_until(lambda: frame.editors.status()["column"] == 6, timeout=5))
        self.assertEqual(1, self.carets(frame))
        send_keys(frame, "ctrl+alt+j")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "ctrl+alt+j")
        self.wait_for_carets(frame, 3)
        self.assertTrue(pump_until(lambda: "3 carets" in frame.position.get_text(), timeout=5), frame.position.get_text())
        self.assertEqual("alpha beta alpha\nalpha gamma\n", frame.editors.text(path), "selecting changes no text")

    def test_select_next_occurrence_from_the_menu(self):
        frame, _path = self.open_text("alpha beta alpha\nalpha gamma\n")
        for expected in (1, 2, 3):
            self.act(frame, "select-next-occurrence")
            self.wait_for_carets(frame, expected)

    def test_select_all_occurrences_then_typing_replaces_each_one(self):
        frame, path = self.open_text("alpha beta alpha\nalpha gamma\n")
        self.act(frame, "select-all-occurrences")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "x")
        self.text_is(frame, path, "x beta x\nx gamma\n")
        send_keys(frame, "y")
        self.text_is(frame, path, "xy beta xy\nxy gamma\n")

    def test_select_all_occurrences_then_backspace_removes_each_one(self):
        frame, path = self.open_text("alpha beta alpha\nalpha gamma\n")
        self.act(frame, "select-all-occurrences")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "BackSpace")
        self.text_is(frame, path, " beta \n gamma\n")

    def test_the_selection_of_a_word_that_occurs_once_stays_one_caret(self):
        frame, _path = self.open_text("alpha beta\n")
        self.act(frame, "select-all-occurrences")
        pump_until(lambda: False, timeout=0.4)
        self.assertEqual(1, self.carets(frame))

    # --------------------------------------------------------------------------------------- carets by line

    def test_add_caret_below_and_above_keep_the_column(self):
        frame, path = self.open_text("abcd\nab\nabcd\n")
        self.goto(frame, 1, 3)
        send_keys(frame, "ctrl+alt+Down")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "ctrl+alt+Down")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "z")  # the short line gives its caret the end of the line
        self.text_is(frame, path, "abzcd\nabz\nabzcd\n")

    def test_the_menu_entries_add_a_caret_above_and_below(self):
        frame, _path = self.open_text("ab\nab\nab\nab\n")
        self.goto(frame, 2)
        self.act(frame, "add-caret-below")
        self.wait_for_carets(frame, 2)
        self.act(frame, "add-caret-above")
        self.wait_for_carets(frame, 3)

    def test_the_last_line_has_no_line_below(self):
        frame, _path = self.open_text("ab\ncd")
        self.goto(frame, 2)
        self.act(frame, "add-caret-below")
        pump_until(lambda: False, timeout=0.4)
        self.assertEqual(1, self.carets(frame), "no caret below the last line")

    def test_return_breaks_the_line_at_every_caret(self):
        frame, path = self.open_text("ab\nab\nab\n")
        send_keys(frame, "ctrl+alt+Down", "ctrl+alt+Down")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "Return")
        self.text_is(frame, path, "\nab\n\nab\n\nab\n")

    def test_backspace_and_delete_work_at_every_caret(self):
        frame, path = self.open_text("abc\nabc\nabc\n")
        self.goto(frame, 1, 2)
        send_keys(frame, "ctrl+alt+Down", "ctrl+alt+Down")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "BackSpace")
        self.text_is(frame, path, "bc\nbc\nbc\n")
        send_keys(frame, "Delete")
        self.text_is(frame, path, "c\nc\nc\n")

    def test_the_delete_and_backspace_commands_work_at_every_caret_too(self):
        frame, path = self.open_text("abc\nabc\nabc\n")
        self.goto(frame, 1, 2)
        send_keys(frame, "ctrl+alt+Down", "ctrl+alt+Down")
        self.wait_for_carets(frame, 3)
        self.assertTrue(frame.editors.command("editor-delete-forward"))
        self.text_is(frame, path, "ac\nac\nac\n")
        self.assertTrue(frame.editors.command("editor-delete-back"))
        self.text_is(frame, path, "c\nc\nc\n")
        self.assertEqual(3, self.carets(frame))

    # ----------------------------------------------------------------------------- select all and splitting

    def test_split_selection_into_lines_after_select_all(self):
        # Select All leaves the cursor where it was; the carets must still be put at the end of every selected line
        frame, path = self.open_text("ab\ncd\nef\n")
        send_keys(frame, "ctrl+a")
        send_keys(frame, "shift+alt+i")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "x")
        self.text_is(frame, path, "abx\ncdx\nefx\n")

    def test_split_selection_into_lines_from_the_menu_after_select_all(self):
        frame, path = self.open_text("ab\ncd\nef\n")
        frame.editors.command("editor-select-all")
        pump_until(lambda: False, timeout=0.3)
        self.act(frame, "split-selection-into-lines")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "BackSpace")
        self.text_is(frame, path, "a\nc\ne\n")

    def test_split_selection_into_lines_of_a_selection_by_keys(self):
        frame, path = self.open_text("ab\ncd\nef\ngh\n")
        self.goto(frame, 2, 2)
        send_keys(frame, "shift+Down", "shift+Down")  # from the second line to the second column of the fourth
        send_keys(frame, "shift+alt+i")
        self.wait_for_carets(frame, 3)
        send_keys(frame, "x")  # at the end of the lines it started in, and where the selection ended in the last one
        self.text_is(frame, path, "ab\ncdx\nefx\ngxh\n")

    def test_select_next_occurrence_after_select_all_keeps_the_whole_selection(self):
        frame, path = self.open_text("alpha beta alpha\n")
        send_keys(frame, "ctrl+a")
        send_keys(frame, "ctrl+alt+j")
        pump_until(lambda: False, timeout=0.4)
        self.assertEqual(1, self.carets(frame), "the whole text is the only match of itself")
        send_keys(frame, "BackSpace")
        self.text_is(frame, path, "")

    # ------------------------------------------------------------------------------------ ending the carets

    def test_escape_ends_the_extra_carets_and_changes_no_text(self):
        frame, path = self.open_text("alpha beta alpha\n")
        self.act(frame, "select-all-occurrences")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "Escape")
        self.wait_for_carets(frame, 1)
        self.assertEqual("alpha beta alpha\n", frame.editors.text(path))
        self.assertTrue(pump_until(lambda: "carets" not in frame.position.get_text(), timeout=5), frame.position.get_text())

    def test_undo_takes_back_the_typing_at_every_caret(self):
        frame, path = self.open_text("alpha beta alpha\n")
        self.act(frame, "select-all-occurrences")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "x")
        self.text_is(frame, path, "x beta x\n")
        self.act(frame, "undo")
        self.text_is(frame, path, "alpha beta alpha\n")

    # ------------------------------------------------------------------------------------------ column mode

    def test_column_mode_is_in_the_status_and_in_the_status_bar(self):
        frame, _path = self.open_text("ab\ncd\n")
        self.assertFalse(frame.editors.status()["column_mode"])
        self.act(frame, "toggle-column-mode")
        self.assertTrue(pump_until(lambda: frame.editors.status()["column_mode"], timeout=5))
        self.assertTrue(pump_until(lambda: "column mode" in frame.position.get_text(), timeout=5), frame.position.get_text())
        self.act(frame, "toggle-column-mode")
        self.assertTrue(pump_until(lambda: not frame.editors.status()["column_mode"], timeout=5))
        self.assertTrue(pump_until(lambda: "column mode" not in frame.position.get_text(), timeout=5))

    def test_the_status_bar_counts_the_carets(self):
        frame, _path = self.open_text("a\na\na\na\n")
        send_keys(frame, "ctrl+alt+Down", "ctrl+alt+Down", "ctrl+alt+Down")
        self.wait_for_carets(frame, 4)
        self.assertTrue(pump_until(lambda: "4 carets" in frame.position.get_text(), timeout=5), frame.position.get_text())


if __name__ == "__main__":
    unittest.main()
