"""The frame as a user of the windows and dialogs facades (``Frame.manage``): it is the main window of the windows facade and comes back
where it was, its dialog windows are windows of the facade (a modal one holds the input while it is open), and every question it
asks is a question of the dialogs facade: answered by the GTK dialogs for a user, and by a script in a test.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import os
import unittest

from ogmkdev.kit.dialogs import Confirm, File, Folder, Scripted, Text
from ogmkdev.kit.windows import Geometry
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, read, write

if GTK_AVAILABLE:
    from gi.repository import Gtk

    from ogmkdev.frame.adapters import GtkDialogs, GtkToolkit, OwnFolderChooser
    from ogmkdev.frame.start import StartWindow
    from ogmkdev.frame.window import MAIN_WINDOW


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class MainWindowTests(FrameTestCase):
    def test_the_frame_is_the_main_window_of_the_windows_facade(self):
        frame = self.frame()
        windows = frame.manage.windows
        self.assertEqual(["main"], windows.names("main"))
        self.assertIs(frame, windows.handle("main"))
        self.assertIsInstance(windows.toolkit, GtkToolkit)
        self.assertIsInstance(frame.manage.dialogs.backend, GtkDialogs)

    def test_the_first_start_has_the_default_size(self):
        frame = self.frame()
        self.assertEqual((1500, 900), frame.get_default_size())
        self.assertEqual(Geometry(width=1500, height=900), MAIN_WINDOW.default)

    def test_the_size_of_the_window_is_kept_for_the_next_start(self):
        frame = self.frame()
        frame.set_default_size(1200, 700)
        self.assertTrue(pump_until(lambda: (frame.get_width(), frame.get_height()) == (1200, 700), timeout=10),
                        "the window has the size it was given")
        frame.close()  # the user closes the window: where it is, is what the next start comes up with
        self.assertFalse(frame.manage.windows.is_open("main"))
        again = self.frame()
        self.assertEqual((1200, 700), again.get_default_size())
        self.assertEqual(["main"], again.manage.windows.names("main"))

    def test_a_window_that_was_kept_maximized_comes_back_maximized_at_the_size_it_had_before(self):
        first = self.frame()
        first.close()
        # what a session leaves behind that ended with a maximized window: the size to come back to, and the flag
        space = first.manage.windows.storage.namespace("ui", "global")
        space.set("windows", {"geometry": {"main": Geometry(-1, -1, 1300, 800, True).as_list()}})
        again = self.frame()
        self.assertEqual((1300, 800), again.get_default_size())
        self.assertTrue(again.is_maximized())

    def test_a_window_that_is_kept_unreadable_comes_back_with_the_default_size(self):
        first = self.frame()
        first.close()
        first.manage.windows.storage.namespace("ui", "global").set("windows", {"geometry": "somewhere"})
        again = self.frame()
        self.assertEqual((1500, 900), again.get_default_size())

    def test_the_other_dialogs_are_not_kept_with_a_place(self):
        frame = self.frame()
        dialog = frame.show_linked_projects()
        frame.close()
        again = self.frame()
        self.assertNotIn("linked-projects", again.manage.windows.registry.snapshot()["geometry"])
        dialog.destroy()


def tear_out(frame, name):
    """What GTK does when a tab is dropped outside of the frame: the notebook asks for a window and moves the tab there."""
    page = frame.shell.page_of(name)
    notebook = page.get_ancestor(Gtk.Notebook)
    notebook.detach_tab(page)
    holder = notebook.emit("create-window", page)
    holder.append_page(page, Gtk.Label(label=frame.widgets.layout.widget(name).title))
    return holder.get_ancestor(Gtk.Window)


def resized(window, width, height):
    window.set_default_size(width, height)
    return pump_until(lambda: (window.get_width(), window.get_height()) == (width, height), timeout=10)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ToolWindowTests(FrameTestCase):
    def test_a_window_of_tools_is_a_tool_window_of_the_facade(self):
        frame = self.frame()
        windows = frame.manage.windows
        self.assertEqual([], windows.names("tool"))
        window = tear_out(frame, "tests")
        self.assertEqual(["tools-1"], windows.names("tool"))
        self.assertIs(window, windows.handle("tools-1"))
        self.assertIs(window, frame.shell.windows()[0])
        self.assertEqual((520, 360), window.get_default_size(), "the size a window of tools has until the user chooses one")

    def test_the_windows_are_numbered_and_a_number_that_is_free_again_is_used_again(self):
        frame = self.frame()
        windows = frame.manage.windows
        first = tear_out(frame, "tests")
        second = tear_out(frame, "problems")
        self.assertEqual(["tools-1", "tools-2"], windows.names("tool"))
        self.assertIs(second, windows.handle("tools-2"))
        first.emit("close-request")
        self.assertEqual(["tools-2"], windows.names("tool"))
        third = tear_out(frame, "run")
        self.assertEqual(["tools-1", "tools-2"], sorted(windows.names("tool")))
        self.assertIs(third, windows.handle("tools-1"))
        for window in (second, third):
            window.emit("close-request")

    def test_a_window_of_tools_comes_up_at_the_size_it_was_closed_at(self):
        frame = self.frame()
        window = tear_out(frame, "tests")
        self.assertTrue(resized(window, 700, 500), "the window has the size it was given")
        window.emit("close-request")  # the user closes it: its tab goes back, its size is kept
        self.assertFalse(frame.manage.windows.is_open("tools-1"))
        again = tear_out(frame, "tests")
        self.assertEqual((700, 500), again.get_default_size())
        again.emit("close-request")

    def test_the_size_of_the_windows_is_kept_for_the_next_start(self):
        frame = self.frame()
        window = tear_out(frame, "tests")
        self.assertTrue(resized(window, 700, 500))
        frame.close()
        next_frame = self.frame()
        self.assertEqual((700, 500), tear_out(next_frame, "tests").get_default_size())
        self.assertIn("tools-1", next_frame.manage.windows.registry.snapshot()["geometry"])


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class DialogWindowTests(FrameTestCase):
    def test_a_dialog_of_the_frame_is_a_modal_window_of_the_facade_while_it_is_open(self):
        frame = self.frame()
        windows = frame.manage.windows
        self.assertIsNone(windows.modal())
        dialog = frame.show_linked_projects()
        self.assertEqual("linked-projects", windows.modal())
        self.assertIs(dialog, windows.handle("linked-projects"))
        self.assertEqual(["linked-projects"], windows.names("dialog"))
        dialog.destroy()  # the Close button
        self.assertIsNone(windows.modal())
        self.assertEqual([], windows.names("dialog"))

    def test_a_dialog_the_user_closes_is_not_open_any_more(self):
        frame = self.frame()
        dialog = frame.edit_run_configurations()
        self.assertEqual("run-configurations", frame.manage.windows.modal())
        dialog.close()  # the close button of the window
        self.assertFalse(frame.manage.windows.is_open("run-configurations"))
        again = frame.edit_run_configurations()  # and it can be opened again
        self.assertEqual("run-configurations", frame.manage.windows.modal())
        again.destroy()

    def test_the_settings_and_the_about_dialog_are_windows_of_the_facade(self):
        frame = self.frame()
        windows = frame.manage.windows
        settings = frame._settings_window("File Tree", scope="project")
        self.assertEqual("settings", windows.modal())
        self.assertEqual("Project Settings", windows.registry.get("settings").title)
        settings.destroy()
        frame.show_about()
        self.assertEqual("about", windows.modal())
        about = windows.handle("about")
        self.assertIsInstance(about, Gtk.AboutDialog)
        about.destroy()
        self.assertEqual([], windows.names("dialog"))

    def test_a_second_dialog_of_a_name_that_is_open_is_made_all_the_same(self):
        frame = self.frame()
        first = frame._settings_window("File Tree", scope="project")
        second = frame._settings_window("Diagnostics")  # the page of another scope, while the first is still there
        self.assertIsNot(first, second)
        self.assertIs(first, frame.manage.windows.handle("settings"), "the one that was first is the one the facade knows")
        second.destroy()
        self.assertTrue(frame.manage.windows.is_open("settings"))
        first.destroy()
        self.assertFalse(frame.manage.windows.is_open("settings"))

    def test_a_question_is_a_modal_window_while_it_waits(self):
        frame = self.frame()
        answers = []
        frame.manage.dialogs.text("Name", "Name of it:", answers.append)
        self.assertIsNotNone(frame.manage.windows.modal(), "the question holds the input")
        asked = [window for window in Gtk.Window.list_toplevels() if window.get_title() == "Name" and window.get_visible()]
        self.assertEqual(1, len(asked))
        asked[0].close()  # dismissed
        self.assertEqual([], answers)
        self.assertIsNone(frame.manage.windows.modal())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class QuestionOfTheFrameTests(FrameTestCase):
    def test_a_confirmation_of_the_frame_is_a_question_of_the_dialogs_facade(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted(True)
        accepted = []
        frame.confirm("Delete it?", "It is gone for good.", "Delete", lambda: accepted.append("yes"))
        self.assertEqual(["yes"], accepted)
        request = backend.shown[0]
        self.assertIsInstance(request, Confirm)
        self.assertEqual(("Delete it?", "It is gone for good.", "Delete"), (request.title, request.text, request.yes))

    def test_a_confirmation_that_is_refused_does_nothing(self):
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted(None)
        accepted = []
        frame.confirm("Delete it?", "It is gone for good.", "Delete", lambda: accepted.append("yes"))
        self.assertEqual([], accepted)

    def test_a_line_of_text_is_asked_through_the_facade(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted("  Cart.php ")
        names = []
        frame.ask_text("New file", "Name:", names.append)
        self.assertEqual(["Cart.php"], names, "the answer is the line without the space around it")
        self.assertIsInstance(backend.shown[0], Text)
        self.assertFalse(backend.shown[0].empty)

    def test_an_empty_line_is_no_answer_unless_the_question_takes_it(self):
        frame = self.frame()
        frame.manage.dialogs.backend = Scripted("", "")
        names = []
        frame.ask_text("New file", "Name:", names.append)
        frame.ask_text("New class", "Imports (empty for none):", names.append, empty=True)
        self.assertEqual([""], names)

    def test_a_new_class_goes_on_when_the_namespace_and_the_imports_are_left_empty(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted("CartItem.php", "", "")
        frame.new_class()
        self.assertEqual(["New class"] * 3, [request.title for request in backend.shown])
        self.assertEqual([False, True, True], [request.empty for request in backend.shown])
        created = os.path.join(self.folder, "CartItem.php")
        self.assertTrue(pump_until(lambda: os.path.isfile(created), timeout=10), "the class file was made")
        self.assertIn("class CartItem", read(created))

    def test_a_new_class_that_is_not_php_does_not_ask_for_a_namespace(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted("Cart.ts", "")
        frame.new_class()
        self.assertEqual(2, len(backend.shown))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "Cart.ts")))


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ChooserOfTheFrameTests(FrameTestCase):
    def test_open_asks_for_a_file_from_the_project_folder(self):
        frame = self.frame()
        path = write(self.folder, "Cart.php", "<?php\nclass Cart {}\n")
        backend = frame.manage.dialogs.backend = Scripted(path)
        frame.open_dialog()
        request = backend.shown[0]
        self.assertIsInstance(request, File)
        self.assertEqual(("Open", self.folder, False), (request.title, request.start, request.save))
        self.wait_for_file(frame, path)

    def test_save_as_asks_for_the_name_of_the_file_to_save(self):
        frame = self.frame()
        frame.add_editor()
        self.assertTrue(pump_until(lambda: not os.path.isabs((frame.editors.status() or {}).get("path", "/")), timeout=20))
        target = os.path.join(self.folder, "fresh.txt")
        backend = frame.manage.dialogs.backend = Scripted(target)
        frame.save_as()
        self.assertTrue(backend.shown[0].save)
        self.assertEqual(("untitled.txt", self.folder), (backend.shown[0].name, backend.shown[0].start))
        self.assertTrue(os.path.isfile(target))

    def test_a_chooser_that_is_dismissed_changes_nothing(self):
        frame = self.frame()
        frame.add_editor()
        self.assertTrue(pump_until(lambda: not os.path.isabs((frame.editors.status() or {}).get("path", "/")), timeout=20))
        frame.manage.dialogs.backend = Scripted(None)
        frame.save_as()
        self.assertEqual([], [name for name in os.listdir(self.folder) if name.endswith(".txt")])

    def test_the_settings_dialog_asks_for_the_folder_to_attach_through_the_frame(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted(os.path.join(self.folder, "vendor"))
        dialog = frame._settings_window("File Tree", scope="project")
        folders, changes = [], []
        dialog._attach_folder(folders, lambda: changes.append(list(folders)))
        self.assertEqual(["vendor"], folders, "kept relative to the project folder")
        self.assertEqual([["vendor"]], changes)
        self.assertIsInstance(backend.shown[0], Folder)
        self.assertEqual("Attach a folder", backend.shown[0].title)
        backend.feed(self.folder, os.path.join(self.folder, "vendor"))  # the project itself, and a folder that is attached
        dialog._attach_folder(folders, lambda: changes.append(list(folders)))
        dialog._attach_folder(folders, lambda: changes.append(list(folders)))
        self.assertEqual(["vendor"], folders)
        self.assertEqual(1, len(changes))
        dialog.destroy()

    def test_the_linked_projects_dialog_asks_for_the_folder_to_link_through_the_frame(self):
        frame = self.frame()
        other = os.path.join(os.path.dirname(self.folder), "other")
        os.makedirs(other)
        backend = frame.manage.dialogs.backend = Scripted(other)
        dialog = frame.show_linked_projects()
        dialog._choose()
        self.assertEqual("Link a Project", backend.shown[0].title)
        self.assertIn(other, [row.get_child().get_label() for row in iter_rows(dialog.list)])
        dialog.destroy()

    def test_the_imports_ask_for_the_file_or_the_folder_they_read(self):
        frame = self.frame()
        backend = frame.manage.dialogs.backend = Scripted(None, None)
        frame.import_kdevelop_project()
        frame.import_jetbrains_project()
        self.assertEqual(["Import KDevelop Project", "Import JetBrains Project"], [request.title for request in backend.shown])
        self.assertIsInstance(backend.shown[0], File)
        self.assertIsInstance(backend.shown[1], Folder)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class OwnChooserTests(FrameTestCase):
    """A window that has no frame behind it asks for a folder with dialogs of its own."""

    def test_the_start_window_shows_the_chooser_of_the_system_over_itself(self):
        chosen = []
        window = StartWindow(self.app, [], {}, chosen.append)
        self.addCleanup(window.destroy)
        self.assertIsInstance(window._choose_folder, OwnFolderChooser)
        window._open_other()
        waiting = window._choose_folder.dialogs.open
        self.assertEqual(1, len(waiting))
        self.assertIsInstance(waiting[0], Gtk.FileChooserNative)
        self.assertEqual("Open Folder", waiting[0].get_title())
        self.assertEqual([], chosen)
        waiting[0].destroy()
        waiting.clear()

    def test_the_folder_that_is_chosen_goes_to_the_window_and_a_dismissed_chooser_does_not(self):
        chosen = []
        window = StartWindow(self.app, [], {}, chosen.append)
        self.addCleanup(window.destroy)
        window._choose_folder.dialogs = Scripted(None, self.folder)
        window._open_other()
        self.assertEqual([], chosen)
        window._open_other()
        self.assertEqual([self.folder], chosen)

    def test_a_dialog_made_on_its_own_has_a_chooser_of_its_own(self):
        from ogmkdev.frame.links_dialog import LinksDialog

        parent = Gtk.Window()
        self.addCleanup(parent.destroy)
        dialog = LinksDialog(parent, lambda: [], lambda folder: folder, lambda folder: folder)
        self.addCleanup(dialog.destroy)
        self.assertIsInstance(dialog._choose_folder, OwnFolderChooser)


def iter_rows(listbox):
    index = 0
    while (row := listbox.get_row_at_index(index)) is not None:
        yield row
        index += 1


if __name__ == "__main__":
    unittest.main()
