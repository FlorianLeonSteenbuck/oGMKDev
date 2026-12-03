"""The TODO words of the focused file follow the text while it is typed: the marks come from the Howl buffer, not from the saved
file, and they are sent again only when the text changed. A saved file sends nothing.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import unittest
from unittest import mock

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, write


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class LiveTodoTests(FrameTestCase):
    def test_a_typed_todo_word_is_sent_to_the_editor_while_the_buffer_is_modified(self):
        path = write(self.folder, "live.py", "x = 1\n")
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        self.assertTrue(frame.editors.insert_before(path, 1, "# TODO: typed\n"))
        self.assertTrue(pump_until(lambda: "typed" in (frame.editors.text(path) or ""), timeout=10))
        with mock.patch.object(frame.editors, "todos", wraps=frame.editors.todos) as todos:
            frame._follow_todo_marks({"modified": True}, path)
            frame._follow_todo_marks({"modified": True}, path)  # the same text again: nothing is sent
        self.assertEqual(1, todos.call_count)
        rows = todos.call_args[0][1]
        self.assertEqual(1, len(rows))
        self.assertEqual((1, "todo-todo"), (rows[0][0], rows[0][3]))  # the kind names the keyword: TODO
        self.assertIn("typed", rows[0][4])

    def test_nothing_is_sent_while_the_buffer_is_saved(self):
        path = write(self.folder, "saved.py", "# TODO: saved\n")
        frame = self.frame(files=(path,))
        self.wait_for_file(frame, path)
        with mock.patch.object(frame.editors, "todos", wraps=frame.editors.todos) as todos:
            frame._follow_todo_marks({"modified": False}, path)
        self.assertEqual(0, todos.call_count)


if __name__ == "__main__":
    unittest.main()
