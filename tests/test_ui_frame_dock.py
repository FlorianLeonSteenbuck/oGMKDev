"""The tool panels of the frame: their tabs move between the left and the bottom panel, and a tab dragged out of the frame gets
a window of its own; closing that window gives the tab back to the left panel.

Needs PyGObject with GTK 4 and a display (run under xvfb-run); otherwise it is skipped.
"""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase

if GTK_AVAILABLE:
    from gi.repository import Gtk


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DockTests(FrameTestCase):
    def test_the_tool_panels_share_a_group_and_their_tabs_move(self):
        frame = self.frame()
        self.assertEqual("ogmkdev-tools", frame.left.get_group_name())
        self.assertEqual("ogmkdev-tools", frame.bottom.get_group_name())
        self.assertTrue(frame.bottom.get_tab_detachable(frame.bottom.get_nth_page(0)))
        self.assertTrue(frame.left.get_tab_reorderable(frame.files_page))

    def test_a_tab_dragged_out_gets_a_window_and_closing_it_gives_the_tab_back(self):
        frame = self.frame()
        page = frame.bottom.get_nth_page(0)
        title = frame.bottom.get_tab_label_text(page)
        frame.bottom.remove_page(0)  # GTK takes the tab out of its notebook when it is dropped outside the frame
        holder = frame.bottom.emit("create-window", page)
        self.assertIsInstance(holder, Gtk.Notebook)
        holder.append_page(page, Gtk.Label(label=title))
        self.assertEqual(1, len(frame._tool_windows))
        frame._tool_windows[0].emit("close-request")
        self.assertEqual(-1, frame.bottom.page_num(page))
        self.assertGreaterEqual(frame.left.page_num(page), 0)
        self.assertEqual(title, frame.left.get_tab_label_text(page))
        self.assertEqual([], frame._tool_windows)


    def labels(self, notebook):
        return [notebook.get_tab_label_text(notebook.get_nth_page(index)) for index in range(notebook.get_n_pages())]

    def test_restore_panels_brings_every_tab_back_to_its_default_place(self):
        frame = self.frame()
        self.assertIn("Tests", self.labels(frame.bottom))
        page = frame.bottom.get_nth_page(0)  # Console
        frame.bottom.remove_page(0)
        holder = frame.bottom.emit("create-window", page)
        holder.append_page(page, Gtk.Label(label="Console"))
        files = frame.files_page
        frame.left.remove_page(frame.left.page_num(files))
        frame.bottom.append_page(files, Gtk.Label(label="Files"))  # a tab in the wrong place
        frame.restore_panels()
        self.assertEqual([], frame._tool_windows)
        self.assertEqual("Console", self.labels(frame.bottom)[0])
        self.assertEqual("Files", self.labels(frame.left)[0])
        self.assertNotIn("Files", self.labels(frame.bottom))
        self.assertEqual("panels restored to the default layout", frame.status.get_text())


if __name__ == "__main__":
    unittest.main()
