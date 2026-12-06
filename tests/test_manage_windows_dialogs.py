"""The windows facade (a toolkit makes the real windows, the registry remembers where they were) and the dialogs facade (the
questions of the program, tracked as modal windows)."""

import os
import tempfile
import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.dialogs import Choice, Confirm, File, Folder, Message, Scripted, Text
from ogmkdev.kit.windows import Geometry, Window
from ogmkdev.manage.dialogs import Dialogs
from ogmkdev.manage.storage import Storage
from ogmkdev.manage.windows import Windows

TOOL = Window("tests-tool", "Tests", "tool", default=Geometry(10, 20, 400, 300))


class FakeToolkit:
    """What makes the windows: a window is a dict, and the user can move it and close it. Like GTK 4 it says nothing when a window
    is destroyed: the windows facade has to ask whether a window is still there."""

    def __init__(self):
        self.created, self.destroyed, self.presented, self.watched, self.gone = [], [], [], [], []

    def create(self, window, geometry):
        handle = {"name": window.name, "geometry": geometry}
        self.created.append(handle)
        return handle

    def present(self, handle):
        self.presented.append(handle["name"])

    def destroy(self, handle):
        self.destroyed.append(handle["name"])
        self.gone.append(handle)

    def geometry(self, handle):
        return handle["geometry"]

    def alive(self, handle):
        return not any(handle is gone for gone in self.gone)

    def watch(self, handle, closing):
        self.watched.append((handle, closing))

    def user_closes(self, handle):
        """The close button: the watchers hear that the window is asked to close, then it is gone."""
        for watched, closing in list(self.watched):
            if watched is handle:
                closing()
        self.gone.append(handle)

    def vanishes(self, handle):
        """The window is destroyed by the program that made it, without the facade: nobody says anything."""
        self.gone.append(handle)


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.toolkit = FakeToolkit()
        self.windows = Windows(self.toolkit)

    def test_a_window_opens_through_the_toolkit_at_its_default_geometry(self):
        handle = self.windows.open(TOOL)
        self.assertEqual(Geometry(10, 20, 400, 300), handle["geometry"])
        self.assertTrue(self.windows.is_open("tests-tool"))
        self.assertIs(handle, self.windows.handle("tests-tool"))
        self.assertEqual(["tests-tool"], self.windows.names("tool"))

    def test_a_window_that_is_open_is_not_opened_again(self):
        self.windows.open(TOOL)
        self.assertIsInstance(self.windows.open(TOOL), Failure)
        self.assertEqual(1, len(self.toolkit.created))

    def test_without_a_toolkit_there_is_nothing_to_open_with(self):
        self.assertIsInstance(Windows().open(TOOL), Failure)

    def test_closing_remembers_where_the_window_was_and_it_comes_back_there(self):
        handle = self.windows.open(TOOL)
        handle["geometry"] = Geometry(300, 200, 640, 480)     # the user moved and resized it
        self.assertTrue(self.windows.close("tests-tool"))
        self.assertEqual(["tests-tool"], self.toolkit.destroyed)
        self.assertFalse(self.windows.is_open("tests-tool"))
        again = self.windows.open(TOOL)
        self.assertEqual(Geometry(300, 200, 640, 480), again["geometry"])

    def test_the_user_closing_a_window_is_told_by_the_toolkit(self):
        handle = self.windows.open(TOOL)
        handle["geometry"] = Geometry(5, 5, 500, 500)
        self.windows.remember("tests-tool")        # the toolkit reads the place before the window goes
        self.assertTrue(self.windows.closed("tests-tool"))
        self.assertEqual([], self.toolkit.destroyed)    # it is gone already: nothing to destroy
        self.assertEqual(Geometry(5, 5, 500, 500), self.windows.open(TOOL)["geometry"])

    def test_a_window_the_user_closes_is_gone_and_comes_back_where_it_was(self):
        handle = self.windows.open(TOOL)
        handle["geometry"] = Geometry(5, 5, 500, 500)
        self.toolkit.user_closes(handle)  # the toolkit said that the window is asked to close: its place is read then
        self.assertFalse(self.windows.is_open("tests-tool"))
        self.assertIsNone(self.windows.handle("tests-tool"))
        self.assertEqual([], self.toolkit.destroyed, "it is gone already: nothing to destroy")
        self.assertEqual(Geometry(5, 5, 500, 500), self.windows.open(TOOL)["geometry"])

    def test_a_window_that_went_without_a_word_is_not_open(self):
        handle = self.windows.open(TOOL, Geometry(1, 2, 300, 200))
        modal = self.windows.open(Window("ask", "Ask", "dialog", modal=True))
        self.assertEqual("ask", self.windows.modal())
        self.toolkit.vanishes(modal)
        self.assertIsNone(self.windows.modal(), "a modal window that is gone holds no input")
        self.assertEqual(["tests-tool"], self.windows.names())
        self.toolkit.vanishes(handle)
        self.assertFalse(self.windows.is_open("tests-tool"))
        self.assertEqual([], self.windows.describe())

    def test_the_name_of_a_window_that_went_without_a_word_can_be_opened_again(self):
        old = self.windows.open(TOOL)
        self.toolkit.vanishes(old)
        new = self.windows.open(TOOL)
        self.assertIsNot(old, new)
        self.assertIs(new, self.windows.handle("tests-tool"))

    def test_a_window_the_program_closes_is_closed(self):
        self.windows.open(TOOL)
        self.assertTrue(self.windows.close("tests-tool"))
        self.assertEqual(["tests-tool"], self.toolkit.destroyed)
        self.assertFalse(self.windows.is_open("tests-tool"))
        self.assertFalse(self.windows.close("tests-tool"))

    def test_every_window_that_is_made_or_adopted_is_watched(self):
        handle = self.windows.open(TOOL)
        main = {"name": "main", "geometry": Geometry()}
        self.windows.adopt(Window("main", "oGMKDev", "main"), main)
        self.windows.adopt(Window("question-1", "Sure?", "dialog", modal=True))  # no window of the toolkit's: nothing to watch
        self.assertEqual([handle, main], [watched for watched, _closing in self.toolkit.watched])

    def test_an_older_window_that_asks_to_close_late_does_not_change_the_one_that_has_its_name_now(self):
        old = self.windows.open(TOOL)
        self.windows.close("tests-tool")
        new = self.windows.open(TOOL, Geometry(9, 9, 900, 900))
        old["geometry"] = Geometry(1, 1, 111, 111)
        self.toolkit.user_closes(old)  # the old window says it closes again
        self.assertTrue(self.windows.is_open("tests-tool"))
        self.assertIs(new, self.windows.handle("tests-tool"))
        self.windows.close("tests-tool")
        self.assertEqual(Geometry(9, 9, 900, 900), self.windows.registry.geometry("tests-tool"))

    def test_closing_a_window_that_is_not_open_is_not_an_error(self):
        self.assertFalse(self.windows.close("nothing"))
        self.assertFalse(self.windows.closed("nothing"))

    def test_present_raises_the_window(self):
        self.assertFalse(self.windows.present("tests-tool"))
        self.windows.open(TOOL)
        self.assertTrue(self.windows.present("tests-tool"))
        self.assertEqual(["tests-tool"], self.toolkit.presented)

    def test_a_given_geometry_wins(self):
        handle = self.windows.open(TOOL, Geometry(1, 2, 300, 200))
        self.assertEqual(Geometry(1, 2, 300, 200), handle["geometry"])

    def test_the_modal_window_holds_the_input(self):
        self.assertIsNone(self.windows.modal())
        self.windows.open(Window("ask", "Ask", "dialog", modal=True))
        self.assertEqual("ask", self.windows.modal())

    def test_an_existing_window_is_adopted(self):
        main = object()
        self.windows.adopt(Window("main", "oGMKDev", "main", default=Geometry(0, 0, 1200, 800)), main)
        self.assertIs(main, self.windows.handle("main"))
        self.assertEqual("main", self.windows.registry.main())
        self.assertIsInstance(self.windows.adopt(Window("main", "again", "main")), Failure)


class KeptWindowsTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.storage = Storage(os.path.join(self._directory.name, "project"), os.path.join(self._directory.name, "config"))

    def tearDown(self):
        self._directory.cleanup()

    def test_the_places_of_the_windows_come_back_in_the_next_session(self):
        first = Windows(FakeToolkit(), storage=self.storage)
        handle = first.open(TOOL)
        handle["geometry"] = Geometry(40, 50, 700, 550)
        self.assertNotIsInstance(first.save(), Failure)
        second = Windows(FakeToolkit(), storage=self.storage)
        self.assertIsNone(second.load())
        self.assertEqual(Geometry(40, 50, 700, 550), second.open(TOOL)["geometry"])

    def test_only_the_places_of_the_main_and_the_tool_windows_are_kept(self):
        windows = Windows(FakeToolkit(), storage=self.storage)
        windows.open(TOOL)
        windows.adopt(Window("main", "oGMKDev", "main"), {"name": "main", "geometry": Geometry(0, 0, 1500, 900)})
        windows.adopt(Window("question-1", "Sure?", "dialog", modal=True))  # a question: no window of the toolkit's
        windows.adopt(Window("dialog-1", "Settings", "dialog", modal=True), {"name": "dialog-1", "geometry": Geometry()})
        windows.open(Window("hint", "", "popup"))
        self.assertNotIsInstance(windows.save(), Failure)
        kept = self.storage.namespace("ui", "global").get("windows")["geometry"]
        self.assertEqual(["main", "tests-tool"], sorted(kept), "a dialog opens over its window, a popup next to the pointer")

    def test_the_place_of_a_window_that_was_not_opened_this_time_stays_kept(self):
        first = Windows(FakeToolkit(), storage=self.storage)
        first.open(TOOL)["geometry"] = Geometry(40, 50, 700, 550)
        first.save()
        second = Windows(FakeToolkit(), storage=self.storage)
        second.load()
        self.assertNotIsInstance(second.save(), Failure)  # a session in which the window was never opened
        third = Windows(FakeToolkit(), storage=self.storage)
        third.load()
        self.assertEqual(Geometry(40, 50, 700, 550), third.open(TOOL)["geometry"])

    def test_nothing_saved_is_not_a_failure(self):
        self.assertIsNone(Windows(FakeToolkit(), storage=self.storage).load())

    def test_without_storage_saving_is_a_failure(self):
        self.assertIsInstance(Windows(FakeToolkit()).save(), Failure)
        self.assertIsInstance(Windows(FakeToolkit()).load(), Failure)


class Holding:
    """A backend that keeps the answer callback: the question stays open until the test answers it."""

    def __init__(self):
        self.open = []

    def show(self, request, answer):
        self.open.append((request, answer))


class DialogsTests(unittest.TestCase):
    def test_a_question_is_asked_and_answered_by_the_backend(self):
        backend = Scripted("Yes it is", True, "b")
        dialogs = Dialogs(backend)
        got = []
        dialogs.text("Name", "Name:", got.append)
        dialogs.confirm("Sure?", "Really?", lambda: got.append("yes"))
        dialogs.choice("Pick", "One of:", ("a", "b"), got.append)
        self.assertEqual(["Yes it is", "yes", "b"], got)
        self.assertEqual([Text, Confirm, Choice], [type(request) for request in backend.shown])
        self.assertEqual(3, len(dialogs.asked))

    def test_the_backend_may_be_replaced_and_the_next_question_goes_to_it(self):
        dialogs = Dialogs(Scripted("first"))
        got = []
        dialogs.text("Name", "Name:", got.append)
        dialogs.backend = Scripted("second")
        dialogs.text("Name", "Name:", got.append)
        self.assertEqual(["first", "second"], got)

    def test_a_cancelled_question_calls_nothing(self):
        dialogs = Dialogs(Scripted(None, None))
        got = []
        dialogs.text("Name", "Name:", got.append)
        dialogs.confirm("Sure?", "Really?", lambda: got.append("yes"), lambda: got.append("no"))
        self.assertEqual(["no"], got)

    def test_folders_and_files_are_questions_too(self):
        backend = Scripted("/some/folder", "/some/file.txt")
        dialogs = Dialogs(backend)
        got = []
        dialogs.folder("Open folder", got.append)
        dialogs.file("Save as", got.append, "Save", save=True, name="new.txt")
        self.assertEqual(["/some/folder", "/some/file.txt"], got)
        self.assertEqual((Folder, File), tuple(type(request) for request in backend.shown))
        self.assertTrue(backend.shown[1].save)

    def test_a_question_is_a_modal_window_while_it_waits(self):
        backend = Holding()
        dialogs = Dialogs(backend)
        got = []
        dialogs.message("Heads up", "Look", "warning", got.append)
        self.assertIsNotNone(dialogs.windows.modal())
        self.assertEqual(["dialog"], [dialogs.windows.registry.get(name).kind for name in dialogs.windows.names()])
        request, answer = backend.open[0]
        self.assertIsInstance(request, Message)
        answer(True)
        self.assertEqual([True], got)
        self.assertIsNone(dialogs.windows.modal())
        self.assertEqual([], dialogs.windows.names())

    def test_two_questions_at_once_are_two_windows(self):
        backend = Holding()
        dialogs = Dialogs(backend)
        dialogs.message("One", "1")
        dialogs.message("Two", "2")
        self.assertEqual(2, len(dialogs.windows.names("dialog")))
        backend.open[0][1](True)
        self.assertEqual(1, len(dialogs.windows.names("dialog")))

    def test_a_dialog_window_of_the_application_is_tracked_until_it_closes(self):
        dialogs = Dialogs()
        closers = []
        window = {"title": "Settings"}

        def open_window(closed):
            closers.append(closed)
            return window

        name = dialogs.custom("Settings", open_window, modal=True)
        self.assertIsNotNone(name)
        self.assertEqual(name, dialogs.windows.modal())
        self.assertIs(window, dialogs.windows.handle(name))
        closers[0]()
        self.assertIsNone(dialogs.windows.modal())
        self.assertFalse(dialogs.windows.is_open(name))

    def test_a_dialog_window_of_the_application_has_a_name_and_is_open_once(self):
        dialogs = Dialogs()
        opened = []

        def open_window(closed):
            opened.append(closed)
            return {"title": "Settings"}

        self.assertEqual("settings", dialogs.custom("Settings", open_window, modal=True, name="settings"))
        self.assertIsNone(dialogs.custom("Settings", open_window, modal=True, name="settings"), "it is open already")
        self.assertEqual(1, len(opened), "the second window was not made")
        opened[0]()
        self.assertEqual("settings", dialogs.custom("Settings", open_window, modal=True, name="settings"))

    def test_a_dialog_window_that_cannot_open_is_not_left_behind(self):
        dialogs = Dialogs()

        def open_window(closed):
            raise RuntimeError("no display")

        self.assertIsNone(dialogs.custom("Settings", open_window))
        self.assertEqual([], dialogs.windows.names())


if __name__ == "__main__":
    unittest.main()
