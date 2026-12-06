"""The GTK adapters of the facades (ogmkdev/frame/adapters.py): the windows that ``GtkToolkit`` makes for the windows facade, and the
questions that ``GtkDialogs`` shows for the dialogs facade. They are used as the frame uses them (through the facades), over a
window of their own, and every dialog is answered the way a user does: by pressing its buttons.

Run under a display: xvfb-run -a python3 -m unittest tests.test_ui_frame_adapters
"""

import os
import tempfile
import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, pump_until, walk

if GTK_AVAILABLE:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, Gtk  # noqa: E402

    from ogmkdev.frame.adapters import GtkDialogs, GtkToolkit  # noqa: E402
    from ogmkdev.frame.window import install_frame_css  # noqa: E402
    from ogmkdev.kit.windows import Geometry, Window  # noqa: E402
    from ogmkdev.manage.dialogs import Dialogs  # noqa: E402
    from ogmkdev.manage.windows import Windows  # noqa: E402


def buttons(window):
    return {widget.get_label(): widget for widget in walk(window) if isinstance(widget, Gtk.Button)}


def labels(window):
    return [widget.get_label() for widget in walk(window) if isinstance(widget, Gtk.Label)]


def entries(window):
    return [widget for widget in walk(window) if isinstance(widget, Gtk.Entry)]


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class AdapterCase(unittest.TestCase):
    """A main window, a windows facade over ``GtkToolkit`` and a dialogs facade over ``GtkDialogs``."""

    def setUp(self):
        install_frame_css("light", "blend")  # the dialogs look as they do in the frame
        self.app = Gtk.Application(application_id="org.ogmkdev.test.adapters", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.app.register(None)
        self.main = Gtk.ApplicationWindow(application=self.app, title="main")
        self.main.set_default_size(640, 420)
        self.main.present()
        self.assertTrue(pump_until(self.main.get_mapped, timeout=10))
        self.toolkit = GtkToolkit(self.main)
        self.backend = GtkDialogs(self.main)
        self.windows = Windows(self.toolkit)
        self.dialogs = Dialogs(self.backend, self.windows)
        self._directory = tempfile.TemporaryDirectory()
        self.folder = self._directory.name

    def tearDown(self):
        for dialog in list(self.backend.open):  # a chooser that nobody answered lets go of the main window before it closes
            if hasattr(dialog, "destroy"):
                dialog.destroy()
        for window in list(Gtk.Window.list_toplevels()):
            window.destroy()
        pump_until(lambda: False, timeout=0.1)
        self._directory.cleanup()

    def others(self):
        """The windows besides the main one that are shown now."""
        return [window for window in Gtk.Window.list_toplevels() if window is not self.main and window.get_visible()]

    def shown_window(self, title=None):
        """The one dialog window that came up (its title is the one given, when there is a title)."""
        self.assertTrue(pump_until(lambda: len(self.others()) >= 1, timeout=10), "no dialog came up")
        found = [window for window in self.others() if title is None or window.get_title() == title]
        self.assertEqual(1, len(found), [window.get_title() for window in self.others()])
        self.assertTrue(pump_until(found[0].get_mapped, timeout=10), "the dialog is not on the screen")
        return found[0]


class ToolkitTests(AdapterCase):
    def test_a_window_is_made_as_the_description_says(self):
        handle = self.windows.open(Window("tools", "Tool window", "tool", default=Geometry(width=500, height=300)))
        self.assertIsInstance(handle, Gtk.Window)
        self.assertEqual("Tool window", handle.get_title())
        self.assertEqual((500, 300), handle.get_default_size())
        self.assertIs(self.main, handle.get_transient_for(), "a tool window stays above the main window")
        self.assertFalse(handle.get_modal())
        self.assertTrue(handle.has_css_class("ogmkdev-frame"), "the tools look in it as they do in the frame")

    def test_a_dialog_is_transient_and_modal_when_it_says_so(self):
        handle = self.windows.open(Window("ask", "Ask", "dialog", modal=True))
        self.assertTrue(handle.get_modal())
        self.assertIs(self.main, handle.get_transient_for())
        self.assertEqual("ask", self.windows.modal())

    def test_a_popup_has_no_title_bar(self):
        handle = self.windows.open(Window("hint", "", "popup"))
        self.assertFalse(handle.get_decorated())

    def test_the_remembered_geometry_is_what_the_window_comes_up_with(self):
        self.windows.registry.set_geometry("tools", Geometry(-1, -1, 720, 480))
        handle = self.windows.open(Window("tools", "Tools", "tool", default=Geometry(width=500, height=300)))
        self.assertEqual((720, 480), handle.get_default_size())

    def test_present_shows_the_window(self):
        handle = self.windows.open(Window("tools", "Tools", "tool"))
        self.assertFalse(handle.get_visible())
        self.assertTrue(self.windows.present("tools"))
        self.assertTrue(pump_until(handle.get_mapped, timeout=10))

    def test_the_geometry_is_the_size_of_the_shown_window(self):
        handle = self.windows.open(Window("tools", "Tools", "tool", default=Geometry(width=520, height=330)))
        self.assertEqual(Geometry(-1, -1, 520, 330, False), self.toolkit.geometry(handle),
                         "before it is shown, the size it was asked for")
        self.windows.present("tools")
        self.assertTrue(pump_until(handle.get_mapped, timeout=10))
        shown = self.toolkit.geometry(handle)
        self.assertEqual((520, 330), (shown.width, shown.height))
        self.assertEqual((-1, -1), (shown.x, shown.y), "GTK 4 does not say where a window is")

    def test_the_program_closing_a_window_remembers_its_size_and_destroys_it(self):
        handle = self.windows.open(Window("tools", "Tools", "tool", default=Geometry(width=520, height=330)))
        self.windows.present("tools")
        self.assertTrue(pump_until(handle.get_mapped, timeout=10))
        self.assertTrue(self.windows.close("tools"))
        self.assertFalse(self.windows.is_open("tools"))
        self.assertNotIn(handle, Gtk.Window.list_toplevels())
        self.assertEqual((520, 330), (self.windows.registry.geometry("tools").width, self.windows.registry.geometry("tools").height))

    def test_the_user_closing_a_window_is_told_to_the_facade_with_the_size_it_had(self):
        handle = self.windows.open(Window("tools", "Tools", "tool", default=Geometry(width=520, height=330)))
        self.windows.present("tools")
        self.assertTrue(pump_until(handle.get_mapped, timeout=10))
        handle.close()  # the close button: the window asks to be closed, then it is gone
        self.assertFalse(self.windows.is_open("tools"))
        kept = self.windows.registry.geometry("tools")
        self.assertEqual((520, 330), (kept.width, kept.height), "the size from before it closed, not the size of a closed window")
        again = self.windows.open(Window("tools", "Tools", "tool"))
        self.assertEqual((520, 330), again.get_default_size(), "it comes back as it was")

    def test_a_window_that_is_adopted_is_watched_too(self):
        self.windows.adopt(Window("main", "main", "main"), self.main)
        self.assertEqual(["main"], self.windows.names("main"))
        self.main.close()
        self.assertEqual([], self.windows.names("main"))


class QuestionTests(AdapterCase):
    def answers(self):
        got = []
        return got, lambda value: got.append(value)

    def test_a_yes_or_no_is_an_alert_whose_default_is_no(self):
        yes, no = [], []
        self.dialogs.confirm("Really?", "Do it for sure?", lambda: yes.append(1), lambda: no.append(1), yes="Do it", no="Nope")
        window = self.shown_window()
        self.assertIn("Really?", labels(window))
        self.assertIn("Do it for sure?", labels(window))
        self.assertEqual({"Nope", "Do it"}, set(buttons(window)))
        self.assertEqual("question-1", self.windows.modal(), "while the question is open the windows facade says so")
        buttons(window)["Do it"].emit("clicked")
        self.assertTrue(pump_until(lambda: yes, timeout=5))
        self.assertEqual([], no)
        self.assertIsNone(self.windows.modal())
        self.assertEqual([], self.backend.open, "nothing is kept once it is answered")

    def test_no_is_an_answer_too(self):
        yes, no = [], []
        self.dialogs.confirm("Really?", "?", lambda: yes.append(1), lambda: no.append(1))
        buttons(self.shown_window())["Cancel"].emit("clicked")
        self.assertTrue(pump_until(lambda: no, timeout=5))
        self.assertEqual([], yes)

    def test_a_message_has_one_button_and_answers_when_it_is_read(self):
        got, done = self.answers()
        self.dialogs.message("Done", "Nothing went wrong.", "info", done)
        window = self.shown_window()
        self.assertEqual({"OK"}, set(buttons(window)))
        buttons(window)["OK"].emit("clicked")
        self.assertTrue(pump_until(lambda: got, timeout=5))
        self.assertEqual([True], got)

    def test_a_line_of_text_is_asked_in_a_window_and_the_answer_is_what_was_typed(self):
        got = []
        self.dialogs.text("New file", "Name of the file:", got.append, default="a.txt")
        window = self.shown_window("New file")
        self.assertIn("Name of the file:", labels(window))
        self.assertTrue(window.get_modal())
        (entry,) = entries(window)
        self.assertEqual("a.txt", entry.get_text())
        entry.set_text("  b.txt ")
        buttons(window)["OK"].emit("clicked")
        self.assertEqual(["b.txt"], got, "answered at once, without the blanks around it")
        self.assertNotIn(window, Gtk.Window.list_toplevels(), "the window is gone")
        self.assertIsNone(self.windows.modal())

    def test_enter_in_the_entry_is_ok(self):
        got = []
        self.dialogs.text("New file", "Name:", got.append)
        window = self.shown_window()
        (entry,) = entries(window)
        entry.set_text("c.txt")
        entry.emit("activate")
        self.assertEqual(["c.txt"], got)

    def test_cancel_and_close_give_no_answer(self):
        got = []
        self.dialogs.text("New file", "Name:", got.append)
        window = self.shown_window()
        entries(window)[0].set_text("never")
        buttons(window)["Cancel"].emit("clicked")
        self.assertTrue(pump_until(lambda: self.windows.modal() is None, timeout=5))
        self.assertEqual([], got)
        self.dialogs.text("New file", "Name:", got.append)
        second = self.shown_window()
        second.close()
        self.assertTrue(pump_until(lambda: self.windows.modal() is None, timeout=5))
        self.assertEqual([], got)
        self.assertEqual([], self.backend.open)

    def test_an_empty_line_is_not_an_answer_to_a_question_that_wants_one(self):
        got = []
        self.dialogs.text("New file", "Name:", got.append)
        window = self.shown_window()
        self.assertFalse(buttons(window)["OK"].get_sensitive(), "there is nothing to answer yet")
        entries(window)[0].set_text("  ")
        self.assertFalse(buttons(window)["OK"].get_sensitive(), "blanks are nothing")
        entries(window)[0].emit("activate")
        self.assertEqual([], got)
        entries(window)[0].set_text("x")
        self.assertTrue(buttons(window)["OK"].get_sensitive())

    def test_an_empty_line_is_an_answer_where_the_question_allows_it(self):
        got = []
        self.dialogs.text("Namespace", "Namespace (empty: from the folder):", got.append, empty=True)
        window = self.shown_window()
        self.assertTrue(buttons(window)["OK"].get_sensitive())
        buttons(window)["OK"].emit("clicked")
        self.assertEqual([""], got)

    def test_the_check_of_the_question_is_shown_under_the_entry_and_holds_ok_back(self):
        got = []

        def check(text):
            return "no blanks in a name" if " " in text else None

        self.dialogs.text("New file", "Name:", got.append, validate=check)
        window = self.shown_window()
        (entry,) = entries(window)
        problem = [widget for widget in walk(window) if isinstance(widget, Gtk.Label) and widget.has_css_class("ogmkdev-problem")][0]
        self.assertFalse(problem.get_visible())
        entry.set_text("a b")
        self.assertTrue(problem.get_visible())
        self.assertEqual("no blanks in a name", problem.get_text())
        pump_until(lambda: False, timeout=0.3)
        red = problem.get_color()  # the colour of the stripe of an error toast, from the CSS of the frame
        self.assertEqual("#D64545", "#%02X%02X%02X" % (round(red.red * 255), round(red.green * 255), round(red.blue * 255)))
        self.assertFalse(buttons(window)["OK"].get_sensitive())
        entry.emit("activate")
        self.assertEqual([], got, "Enter does not get round the check")
        entry.set_text("ab")
        self.assertFalse(problem.get_visible())
        self.assertTrue(buttons(window)["OK"].get_sensitive())
        entry.emit("activate")
        self.assertEqual(["ab"], got)

    def test_an_answer_may_ask_the_next_question_at_once(self):
        got = []
        self.dialogs.text("New class", "File name:",
                          lambda name: self.dialogs.text("New class", f"Namespace for {name}:", got.append))
        first = self.shown_window()
        entries(first)[0].set_text("Cart.php")
        buttons(first)["OK"].emit("clicked")
        second = self.shown_window()
        self.assertIsNot(first, second)
        self.assertIn("Namespace for Cart.php:", labels(second))
        self.assertIs(self.main, second.get_transient_for(), "over the window in use, not over the window that has just closed")
        entries(second)[0].set_text("App")
        buttons(second)["OK"].emit("clicked")
        self.assertEqual(["App"], got)

    def test_a_choice_is_made_in_a_drop_down(self):
        got = []
        self.dialogs.choice("Pick", "Which one?", ["alpha", "beta", "gamma"], got.append, default=1)
        window = self.shown_window("Pick")
        (dropdown,) = [widget for widget in walk(window) if isinstance(widget, Gtk.DropDown)]
        self.assertEqual(1, dropdown.get_selected(), "the default is selected")
        dropdown.set_selected(2)
        buttons(window)["OK"].emit("clicked")
        self.assertEqual(["gamma"], got)

    def test_the_chooser_of_a_folder_is_the_native_one_and_opens_where_it_was_told(self):
        got = []
        self.dialogs.folder("Pick a folder", got.append, accept="Pick", start=self.folder)
        native = self.backend.open[-1]
        self.assertIsInstance(native, Gtk.FileChooserNative)
        self.assertEqual("Pick a folder", native.get_title())
        self.assertEqual("Pick", native.get_accept_label())
        self.assertEqual(Gtk.FileChooserAction.SELECT_FOLDER, native.get_action())
        self.assertTrue(pump_until(lambda: native.get_current_folder() is not None, timeout=10))
        self.assertEqual(self.folder, native.get_current_folder().get_path())
        self.assertEqual("question-1", self.windows.modal())
        native.get_file = lambda: Gio.File.new_for_path(self.folder)  # what the user chose
        native.emit("response", Gtk.ResponseType.ACCEPT)
        self.assertEqual([self.folder], got)
        self.assertIsNone(self.windows.modal())
        self.assertEqual([], self.backend.open)

    def test_the_chooser_of_a_file_to_save_suggests_its_name(self):
        got = []
        self.dialogs.file("Save As", got.append, accept="Save", save=True, start=self.folder, name="untitled.txt")
        native = self.backend.open[-1]
        self.assertEqual(Gtk.FileChooserAction.SAVE, native.get_action())
        self.assertEqual("untitled.txt", native.get_current_name())
        native.get_file = lambda: Gio.File.new_for_path(os.path.join(self.folder, "x.txt"))
        native.emit("response", Gtk.ResponseType.ACCEPT)
        self.assertEqual([os.path.join(self.folder, "x.txt")], got)

    def test_the_chooser_of_a_file_to_open_and_a_cancel(self):
        got = []
        self.dialogs.file("Open", got.append, accept="Open", start=self.folder)
        native = self.backend.open[-1]
        self.assertEqual(Gtk.FileChooserAction.OPEN, native.get_action())
        native.emit("response", Gtk.ResponseType.CANCEL)
        self.assertEqual([], got)
        self.assertIsNone(self.windows.modal())
        self.assertEqual([], self.backend.open)

    def test_the_question_is_asked_over_the_window_the_user_is_working_in(self):
        other = Gtk.Window(title="Preferences", transient_for=self.main)
        other.present()
        self.assertTrue(pump_until(other.get_mapped, timeout=10))
        shown = []
        original = self.backend.parent
        self.backend.parent = lambda: shown.append(original()) or shown[-1]
        self.dialogs.text("Ask", "?", lambda _text: None)
        self.assertEqual(1, len(shown))
        self.assertIn(shown[0], (self.main, other), "the window in use, or the main window while no window system tells which")


if __name__ == "__main__":
    unittest.main()
