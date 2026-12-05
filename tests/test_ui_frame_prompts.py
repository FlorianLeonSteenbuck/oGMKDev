"""Howl has no command line, and the frame builds no bar in its place: the keys that used to open it open nothing, and what
Howl used to ask in it is the frame's business, in native dialogs only (a file that changed on disk is not overwritten
before the frame asks; a buffer without a file is named in Save As).

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; the key tests also need xdotool.
Otherwise they are skipped.
"""

import os
import shutil
import subprocess
import time
import unittest

from tests.frame_support import FrameTestCase, GTK_AVAILABLE, SKIP_REASON, pump_until, read, walk, write

# the keys that opened the command line of Howl (find, switch buffer, run, go to line, replace, ...)
OLD_COMMAND_LINE_KEYS = ("ctrl+f", "ctrl+b", "ctrl+r", "ctrl+g", "ctrl+h", "alt+s", "alt+g", "ctrl+shift+v")


def _xid(frame):
    """The X11 window of a frame (the tests run on Xvfb), or None."""
    try:
        import gi

        gi.require_version("GdkX11", "4.0")
        from gi.repository import GdkX11

        return GdkX11.X11Surface.get_xid(frame.get_surface())
    except (ImportError, ValueError, AttributeError, TypeError):
        return None


def _send_keys(frame, *keys) -> None:
    """Real key presses to the window of the frame (under xvfb there is no window manager: the window is focused first, and
    other windows of the process, left by earlier tests, must not take the keys)."""
    xid = _xid(frame)
    if xid is not None:
        windows = [str(xid)]
    else:
        windows = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(os.getpid())],
                                 capture_output=True, text=True).stdout.split()
    for window in windows:
        subprocess.run(["xdotool", "windowfocus", window], check=False, capture_output=True)
    pump_until(lambda: False, timeout=0.4)
    for key in keys:
        subprocess.run(["xdotool", "key", "--clearmodifiers", key], check=False)
        pump_until(lambda: False, timeout=0.5)


def _editor_widgets(page):
    """The GTK widgets that make the Howl editor of a page: its window content, and what that holds directly."""
    content = page.get_first_child()
    parts = []
    child = content.get_first_child() if content is not None else None
    while child is not None:
        parts.append(child)
        child = child.get_next_sibling()
    return content, parts


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class NoCommandLineTests(FrameTestCase):
    def test_the_keys_of_the_old_command_line_open_nothing(self):
        path = write(self.folder, "notes.txt", "alpha\nbeta\ngamma\n")
        frame = self.frame([path])
        self.focus(frame, path)
        page = frame.area.current_page()
        pump_until(lambda: False, timeout=0.8)
        # the keys do reach the editor: Ctrl+End goes to the end of the text
        _send_keys(frame, "ctrl+End")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == 4, timeout=5),
                        "the key presses do not reach the Howl editor, so this test would prove nothing")
        _send_keys(frame, "ctrl+Home")
        _content, parts = _editor_widgets(page)
        grid = parts[0]
        height = grid.get_height()
        shown = [part.get_height() for part in parts if part.get_visible()]
        self.assertGreater(height, 100)
        for key in OLD_COMMAND_LINE_KEYS:
            with self.subTest(key=key):
                _send_keys(frame, key)
                _content, now = _editor_widgets(page)
                self.assertEqual(len(parts), len(now), f"{key} added a part to the editor")
                self.assertEqual(height, grid.get_height(), f"{key} took height from the editor: a bar opened under it")
                self.assertEqual(shown, [part.get_height() for part in now if part.get_visible()],
                                 f"{key} changed what is shown in the editor")
        self.assertEqual("alpha\nbeta\ngamma\n", frame.editors.text(path), "no key typed anything into the text")
        self.assertEqual(1, (frame.editors.status() or {}).get("line"), "the cursor is where it was")

    def test_ctrl_s_and_ctrl_o_belong_to_the_frame(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path])
        self.focus(frame, path)
        self.assertEqual(["<Control>s"], list(self.app.get_accels_for_action("win.save")))
        self.assertEqual(["<Control>o"], list(self.app.get_accels_for_action("win.open")))
        saved = []
        frame.save_current = lambda: saved.append(True)  # the action looks the method up when it runs
        _send_keys(frame, "ctrl+s")
        self.assertEqual([True], saved, "Ctrl+S in the editor reaches the frame, not a Howl command")


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SaveAsksNativelyTests(FrameTestCase):
    def _changed_on_disk(self, frame, path):
        """The editor has unsaved text, and another program writes the file."""
        self.assertTrue(frame.editors.insert_before(path, 1, "mine\n"))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("modified"), timeout=10))
        time.sleep(0.05)  # the etag of a file is its modification time: it must differ
        write(self.folder, os.path.basename(path), "theirs\n")
        self.assertTrue(pump_until(lambda: frame.editors.modified_on_disk(path), timeout=10))

    def _record_questions(self, frame):
        questions = []
        frame.confirm = lambda title, detail, accept, on_accept: questions.append((title, detail, accept, on_accept))
        return questions

    def test_a_file_that_changed_on_disk_is_not_overwritten_before_the_question_is_answered(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path])
        self.focus(frame, path)
        questions = self._record_questions(frame)
        self._changed_on_disk(frame, path)
        frame.save_current()
        self.assertEqual(1, len(questions), "the frame asks")
        title, detail, accept, on_accept = questions[0]
        self.assertIn("notes.txt", detail)
        self.assertEqual("Overwrite", accept)
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual("theirs\n", read(path), "nothing was written while the question is open")
        on_accept()  # the answer is yes
        self.assertTrue(pump_until(lambda: read(path) == "mine\nalpha\n", timeout=10), "the editor's text was saved")
        self.assertFalse(frame.editors.modified_on_disk(path))

    def test_a_file_that_did_not_change_is_saved_without_a_question(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path])
        self.focus(frame, path)
        questions = self._record_questions(frame)
        self.assertTrue(frame.editors.insert_before(path, 1, "mine\n"))
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("modified"), timeout=10))
        frame.save_current()
        self.assertTrue(pump_until(lambda: read(path) == "mine\nalpha\n", timeout=10))
        self.assertEqual([], questions)

    def test_a_buffer_without_a_file_goes_to_save_as(self):
        frame = self.frame([])
        asked = []
        frame.save_as = lambda: asked.append(True)
        frame.save_current()
        self.assertEqual([True], asked, "an untitled buffer is named in Save As: Howl shows no prompt")

    def test_autosave_does_not_overwrite_what_another_program_wrote(self):
        path = write(self.folder, "notes.txt", "alpha\n")
        frame = self.frame([path], autosave=True)
        self.focus(frame, path)
        self._changed_on_disk(frame, path)
        frame._dirty_since[path] = time.monotonic() - 60  # it has been modified long enough
        frame._autosave_tick(frame.editors.status(), path)
        self.assertIn("not autosaved", frame.status.get_text())  # the status line says so (later messages replace it)
        pump_until(lambda: False, timeout=0.5)
        self.assertEqual("theirs\n", read(path))


if __name__ == "__main__":
    unittest.main()
