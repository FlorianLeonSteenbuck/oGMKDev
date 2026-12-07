"""The panes of the frame (split right, down, four and six; closing a pane keeps its files), the tabs that are dragged from one pane to
another with the mouse, the local history of a saved file (kept outside the project), the autosave and index options at start, and the
clear-index option.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped. The drags are made with xdotool.
"""

import os
import shutil
import unittest
from unittest import mock

from ogmkdev import indexbuild
from ogmkdev.frame.analysis import _cache_path
from ogmkdev.frame.window import Frame
from tests.frame_support import (FrameTestCase, GTK_AVAILABLE, SKIP_REASON, center_in, drag_with_mouse, pump_until, send_keys,
                                 write)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class PaneTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.a = write(self.folder, "a.txt", "one\ntwo\n")
        self.b = write(self.folder, "b.txt", "bee\n")

    def test_split_right_down_and_four_panes_and_closing_them(self):
        frame = self.frame([self.a])
        self.assertEqual(len(frame.area.panes), 1)
        frame.split_right()
        self.assertEqual(len(frame.area.panes), 2)
        frame.split_down()
        self.assertEqual(len(frame.area.panes), 3)
        frame.close_active_pane()
        self.assertEqual(len(frame.area.panes), 2)
        frame.close_active_pane()
        self.assertEqual(len(frame.area.panes), 1)
        frame.split_four()
        self.assertEqual(len(frame.area.panes), 4)
        for _ in range(3):
            frame.close_active_pane()
        self.assertEqual(len(frame.area.panes), 1)

    def test_six_panes_and_the_open_file_stays_open(self):
        frame = self.frame([self.a])
        frame.split_six()
        self.assertEqual(len(frame.area.panes), 6)
        self.assertIn(self.a, frame.editors.files())

    def test_closing_a_pane_keeps_the_files_open_in_the_neighbour(self):
        frame = self.frame([self.a])
        frame.split_right()
        frame.open_file(self.b)
        self.wait_for_file(frame, self.b)
        frame.close_active_pane()
        self.assertEqual(len(frame.area.panes), 1)
        self.assertTrue({self.a, self.b} <= set(frame.editors.files()))  # Howl may hold buffers of earlier tests

    def test_the_last_pane_is_kept(self):
        frame = self.frame([self.a])
        frame.close_active_pane()
        self.assertEqual(len(frame.area.panes), 1)
        self.wait_for_file(frame, self.a)

    def test_saving_keeps_a_local_history_outside_the_project(self):
        frame = self.frame([self.a])
        self.focus(frame, self.a)
        frame.editors.insert_before(self.a, 1, "zero\n")
        frame.editors.command("save")
        self.assertTrue(pump_until(lambda: "save" in [r.label for r in frame.local_history.revisions(self.a)],
                                   timeout=15))
        revisions = frame.local_history.revisions(self.a)
        self.assertEqual(revisions[-1].label, "opened")  # the state when the file was first seen
        self.assertEqual(frame.local_history.content(revisions[-1]), "one\ntwo\n")
        self.assertIn("+zero", frame.local_history.patch_set(revisions))
        self.assertFalse(frame.local_history.base.startswith(self.folder))

    def test_the_autosave_setting_is_read_at_start_and_can_be_forced(self):
        self.assertTrue(self.frame([self.b], autosave=True).autosave_enabled)
        self.assertFalse(self.frame([self.b], autosave=False).autosave_enabled)

    def test_clear_index_removes_the_cached_index_before_the_index_is_built(self):
        cache = _cache_path(self.folder)
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w", encoding="utf-8") as handle:
            handle.write("{}")
        # the index is built on a worker thread: the check is made when the build is requested, which the
        # frame does after it has dropped the cache
        exists_when_requested = []
        original = indexbuild.IndexBuilder.request

        def request(builder, *args, **kwargs):
            exists_when_requested.append(os.path.exists(cache))
            return original(builder, *args, **kwargs)

        with mock.patch.object(indexbuild.IndexBuilder, "request", request):
            frame = Frame(self.app, self.folder, [self.b], "light", "blend", clear_index=True)
        self._frames.append(frame)
        self.assertTrue(exists_when_requested)
        self.assertFalse(any(exists_when_requested))


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class TabDragTests(FrameTestCase):
    """Tabs dragged with a real mouse: from a pane to another, within a pane, and let go of over nothing. A tab that is dropped is shown
    in the pane it was dropped in, which is the pane in use, with its editor (the file is not closed and opened again), and a pane that
    has lost its last tab is gone."""

    def setUp(self):
        super().setUp()
        self.a = write(self.folder, "a.php", "<?php\n// a\n")
        self.b = write(self.folder, "b.php", "<?php\n// b\n")
        self.c = write(self.folder, "c.php", "<?php\n// c\n")
        self.d = write(self.folder, "d.php", "<?php\n// d\n")

    def layout(self, frame):
        """What every pane shows: the names of its tabs, and the one that is shown (None for a pane without a tab)."""
        result = []
        for notebook in frame.area.panes:
            names = [os.path.basename(frame.area.pages.get(notebook.get_nth_page(at)) or "?") for at in range(notebook.get_n_pages())]
            result.append((names, names[notebook.get_current_page()] if names else None))
        return result

    def page(self, frame, path):
        return next(page for page, known in frame.area.pages.items() if known == path)

    def in_use(self, frame):
        return frame.area.panes.index(frame.area.active)

    def two_panes(self):
        """a.php and b.php in the first pane, c.php in the second one (in use)."""
        frame = self.frame([self.a, self.b])
        frame.area.split_right()
        frame.open_file(self.c)
        self.wait_for_file(frame, self.c)
        pump_until(lambda: False, timeout=1.0)
        self.assertEqual([(["a.php", "b.php"], "b.php"), (["c.php"], "c.php")], self.layout(frame))
        return frame

    def drag(self, frame, path, onto, past=250):
        """A real drag of the tab of ``path`` to the free part of the tab bar after the last tab of the pane ``onto`` (a file of it).
        Over a tab, GTK shows that tab when the pointer has rested there for half a second, whenever the drop is."""
        pane = frame.area._notebook_of(self.page(frame, onto))
        last = center_in(frame.area.tabs[pane.get_nth_page(pane.get_n_pages() - 1)], frame)
        start = center_in(frame.area.tabs[self.page(frame, path)], frame)
        self.assertTrue(drag_with_mouse(frame, start, (last[0] + past, last[1]), steps=30), "the drag was made")
        pump_until(lambda: False, timeout=1.0)  # past the time GTK has for the tab under the pointer

    def test_a_tab_dragged_to_another_pane_is_shown_there_with_its_editor(self):
        frame = self.two_panes()
        page = self.page(frame, self.b)
        label, tab, language = frame.area.labels[page], frame.area.tabs[page], frame.area.languages[page]
        count = len(frame.area.pages)
        self.drag(frame, self.b, onto=self.c)
        self.assertEqual([(["a.php"], "a.php"), (["c.php", "b.php"], "b.php")], self.layout(frame))
        self.assertEqual(1, self.in_use(frame), "the pane it was dropped in is the one in use")
        self.assertIs(page, self.page(frame, self.b), "it is the page it was: its editor went along")
        self.assertEqual(count, len(frame.area.pages))
        self.assertIs(label, frame.area.labels[page])
        self.assertIs(tab, frame.area.tabs[page])
        self.assertEqual(language, frame.area.languages[page], "and its tab has the colour of its language")
        self.assertIn(self.b, frame.editors.files(), "the file was not closed")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == self.b, timeout=5), "the keyboard is in it")
        before = frame.editors.text(self.b)
        send_keys(frame, "z")
        self.assertTrue(pump_until(lambda: frame.editors.text(self.b) != before, timeout=5), "a key goes into the editor that moved")
        self.assertEqual("<?php\n// c\n", frame.editors.text(self.c), "and the editor of the other tab is as it was")

    def test_the_last_tab_of_a_pane_dragged_away_takes_the_pane_with_it(self):
        frame = self.two_panes()
        self.drag(frame, self.a, onto=self.c)
        self.assertEqual([(["b.php"], "b.php"), (["c.php", "a.php"], "a.php")], self.layout(frame))
        self.drag(frame, self.b, onto=self.c)
        self.assertEqual([(["c.php", "a.php", "b.php"], "b.php")], self.layout(frame), "the pane without a tab is gone")
        self.assertEqual(0, self.in_use(frame))
        self.assertEqual({self.a, self.b, self.c}, set(frame.area.pages.values()), "no file was closed")
        self.assertEqual(3, len(frame.area.labels), "and the tabs are all known")
        self.assertEqual(3, len(frame.area.tabs))
        self.assertEqual(3, len(frame.area.languages))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == self.b, timeout=5))

    def three_panes(self):
        """a.php in the first pane, c.php in the second one and d.php in the third one, which is below the second one (in use)."""
        frame = self.frame([self.a])
        frame.area.split_right()
        frame.open_file(self.c)
        frame.area.split_down()
        frame.open_file(self.d)
        self.wait_for_file(frame, self.d)
        pump_until(lambda: False, timeout=1.0)
        self.assertEqual([(["a.php"], "a.php"), (["c.php"], "c.php"), (["d.php"], "d.php")], self.layout(frame))
        return frame

    def test_the_pane_that_a_dragged_last_tab_went_to_is_the_pane_in_use(self):
        """Three panes: the first one has one tab, and its neighbour (the one that takes its place) is the second one; the tab goes to the
        third one, which is the pane in use afterwards, with the keyboard in the editor of the tab."""
        frame = self.three_panes()
        self.drag(frame, self.a, onto=self.d)
        self.assertEqual([(["c.php"], "c.php"), (["d.php", "a.php"], "a.php")], self.layout(frame))
        self.assertEqual(1, self.in_use(frame), "the pane the tab went to, not the pane that took the place of the one that went")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("path") == self.a, timeout=5),
                        "the keyboard is in its editor")

    def test_a_tab_dragged_within_its_pane_only_changes_its_place(self):
        frame = self.two_panes()
        panes = len(frame.area.panes)
        pages = dict(frame.area.pages)
        start = center_in(frame.area.tabs[self.page(frame, self.a)], frame)
        end = center_in(frame.area.tabs[self.page(frame, self.b)], frame)
        self.assertTrue(drag_with_mouse(frame, start, (end[0] + 30, end[1]), steps=30))
        pump_until(lambda: False, timeout=1.0)
        self.assertEqual(["b.php", "a.php"], self.layout(frame)[0][0])
        self.assertEqual(panes, len(frame.area.panes))
        self.assertEqual(pages, frame.area.pages, "the same pages, the same files")

    def test_a_tab_that_is_let_go_of_over_nothing_stays_where_it_is(self):
        frame = self.two_panes()
        pages = dict(frame.area.pages)
        start = center_in(frame.area.tabs[self.page(frame, self.b)], frame)
        self.assertTrue(drag_with_mouse(frame, start, (start[0], frame.get_height() - 4), steps=30))  # down into the status line
        pump_until(lambda: False, timeout=1.0)
        self.assertEqual([["a.php", "b.php"], ["c.php"]], [names for names, _shown in self.layout(frame)])
        self.assertEqual(pages, frame.area.pages)
        self.assertEqual(2, len(frame.area.panes))

    def test_the_tabs_of_a_window_are_not_dropped_into_another_window(self):
        """Every window has panes of its own group: a tab dragged over the panes of another window would land in a window that does not
        know the editor it holds."""
        first = self.frame([self.a])
        second = self.frame([self.b])
        first.area.split_right()
        second.area.split_down()
        groups = {first.area.group, second.area.group}
        self.assertEqual(2, len(groups), "each area has a group")
        for frame in (first, second):
            self.assertEqual(2, len(frame.area.panes))
            for pane in frame.area.panes:
                self.assertEqual(frame.area.group, pane.get_group_name())


if __name__ == "__main__":
    unittest.main()
