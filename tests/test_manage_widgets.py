"""The widgets facade: the layout of the kit, shown by a shell. Hide, show, move and pinned widgets, the drop targets of a
drag, the layout kept between sessions, and widgets that register after it was loaded."""

import os
import tempfile
import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.widgets import Layout, Widget
from ogmkdev.manage.storage import Storage
from ogmkdev.manage.widgets import Widgets

FILES = Widget("files", "Files", "left", pinned=True, order=10)
PROBLEMS = Widget("problems", "Problems", "bottom", order=10)
TESTS = Widget("tests", "Tests", "bottom", order=20)
OUTLINE = Widget("outline", "Outline", "left", order=20)


class FakeShell:
    """What shows the layout: it keeps what it was told to show."""

    def __init__(self):
        self.renders = []

    def render(self, layout):
        self.renders.append({"sides": {side: layout.shown_on(side) for side in ("left", "bottom", "right")},
                             "top": {side: layout.top_of(side) for side in ("left", "bottom", "right")},
                             "open": {side: layout.side_is_open(side) for side in ("left", "bottom", "right")}})

    @property
    def last(self):
        return self.renders[-1]


class WidgetsTests(unittest.TestCase):
    def setUp(self):
        self.shell = FakeShell()
        self.widgets = Widgets(shell=self.shell)
        for widget in (FILES, OUTLINE, PROBLEMS, TESTS):
            self.widgets.register(widget)

    def test_registered_widgets_are_shown_on_their_sides_in_order(self):
        self.assertEqual(("files", "outline"), self.shell.last["sides"]["left"])
        self.assertEqual(("problems", "tests"), self.shell.last["sides"]["bottom"])
        self.assertEqual((), self.shell.last["sides"]["right"])
        self.assertFalse(self.shell.last["open"]["right"])

    def test_a_name_is_registered_once(self):
        self.assertIsInstance(self.widgets.register(FILES), Failure)

    def test_attach_shows_the_layout_at_once(self):
        late = FakeShell()
        self.widgets.attach(late)
        self.assertEqual(1, len(late.renders))
        self.assertEqual(("problems", "tests"), late.last["sides"]["bottom"])

    def test_hide_and_show_keep_the_place(self):
        self.assertTrue(self.widgets.hide("problems"))
        self.assertEqual(("tests",), self.shell.last["sides"]["bottom"])
        self.assertFalse(self.widgets.is_shown("problems"))
        self.assertTrue(self.widgets.show("problems"))
        self.assertEqual(("problems", "tests"), self.shell.last["sides"]["bottom"])
        self.assertEqual("problems", self.shell.last["top"]["bottom"])

    def test_a_side_with_everything_hidden_closes_and_opens_again_with_show(self):
        self.widgets.hide("problems")
        self.widgets.hide("tests")
        self.assertFalse(self.shell.last["open"]["bottom"])
        self.widgets.show("tests")
        self.assertTrue(self.shell.last["open"]["bottom"])
        self.assertEqual("tests", self.shell.last["top"]["bottom"])

    def test_toggle_answers_whether_the_widget_is_shown_now(self):
        self.assertFalse(self.widgets.toggle("tests"))
        self.assertTrue(self.widgets.toggle("tests"))

    def test_an_unknown_widget_is_not_shown_and_not_hidden(self):
        self.assertFalse(self.widgets.show("nothing"))
        self.assertFalse(self.widgets.hide("nothing"))
        self.assertFalse(self.widgets.select("nothing"))

    def test_a_side_is_collapsed_and_expanded_without_losing_its_widgets(self):
        self.widgets.collapse("bottom")
        self.assertFalse(self.shell.last["open"]["bottom"])
        self.assertEqual(("problems", "tests"), self.shell.last["sides"]["bottom"])
        self.assertTrue(self.widgets.toggle_side("bottom"))
        self.assertTrue(self.shell.last["open"]["bottom"])
        self.assertFalse(self.widgets.toggle_side("bottom"))

    def test_a_side_with_nothing_shown_cannot_be_opened(self):
        self.assertFalse(self.widgets.toggle_side("right"))

    def test_a_widget_moves_to_the_right_side_that_was_empty(self):
        self.assertEqual("right", self.widgets.move("tests", "right"))
        self.assertEqual(("tests",), self.shell.last["sides"]["right"])
        self.assertTrue(self.shell.last["open"]["right"])
        self.assertEqual(("problems",), self.shell.last["sides"]["bottom"])

    def test_a_pinned_widget_stays_on_its_side(self):
        answer = self.widgets.move("files", "right")
        self.assertIsInstance(answer, Failure)
        self.assertIn("pinned", answer)
        self.assertEqual("left", self.widgets.layout.side_of("files"))
        # it can be hidden and shown, and put in another place on its own side
        self.assertTrue(self.widgets.hide("files"))
        self.assertTrue(self.widgets.show("files"))
        self.assertEqual("left", self.widgets.move("files", "left", 1))
        self.assertEqual(("outline", "files"), self.shell.last["sides"]["left"])

    def test_the_drop_targets_are_all_sides_also_the_empty_ones_and_none_for_a_pinned_widget(self):
        self.assertEqual(("left", "bottom", "right"), self.widgets.drop_targets("tests"))
        self.assertEqual((), self.widgets.drop_targets("files"))
        self.assertEqual((), self.widgets.drop_targets("nothing"))
        self.widgets.collapse("right")
        self.assertIn("right", self.widgets.drop_targets("problems"))

    def test_a_move_the_user_made_is_followed_without_rendering_again(self):
        renders = len(self.shell.renders)
        self.assertEqual("right", self.widgets.observe("problems", "right"))
        self.assertEqual("right", self.widgets.layout.side_of("problems"))
        self.assertEqual(renders, len(self.shell.renders))

    def test_a_move_of_a_pinned_widget_the_user_made_is_refused_and_the_shell_puts_it_back(self):
        renders = len(self.shell.renders)
        self.assertIsInstance(self.widgets.observe("files", "bottom"), Failure)
        self.assertEqual(renders + 1, len(self.shell.renders))
        self.assertEqual(("files", "outline"), self.shell.last["sides"]["left"])

    def test_a_widget_can_be_torn_out_into_a_window_and_taken_back(self):
        self.assertEqual("window", self.widgets.move("tests", "window"))
        self.assertEqual(("problems",), self.shell.last["sides"]["bottom"])
        self.assertEqual("window", self.widgets.layout.side_of("tests"))
        self.widgets.move("tests", "bottom")
        self.assertEqual(("problems", "tests"), self.shell.last["sides"]["bottom"])

    def test_restore_panels_puts_everything_back(self):
        self.widgets.move("tests", "right")
        self.widgets.hide("problems")
        self.widgets.collapse("left")
        self.widgets.reset()
        self.assertEqual(("problems", "tests"), self.shell.last["sides"]["bottom"])
        self.assertEqual(("files", "outline"), self.shell.last["sides"]["left"])
        self.assertTrue(self.shell.last["open"]["left"])

    def test_the_overview_lists_the_sides(self):
        lines = self.widgets.describe()
        self.assertTrue(lines[0].startswith("left"))
        self.assertIn("files*!", lines[0])
        self.assertTrue(any(line.startswith("right") and "empty" in line for line in lines))


class KeptLayoutTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.folder = self._directory.name
        self.config = os.path.join(self.folder, "config")
        self.project = os.path.join(self.folder, "project")
        os.makedirs(self.project)

    def tearDown(self):
        self._directory.cleanup()

    def widgets(self, *registered):
        widgets = Widgets(shell=FakeShell(), storage=Storage(self.project, self.config))
        for widget in registered:
            widgets.register(widget)
        return widgets

    def test_the_layout_comes_back_in_the_next_session(self):
        first = self.widgets(FILES, OUTLINE, PROBLEMS, TESTS)
        first.move("tests", "right")
        first.hide("problems")
        first.collapse("left")
        first.save()
        second = self.widgets(FILES, OUTLINE, PROBLEMS, TESTS)
        self.assertIsNone(second.load())
        self.assertEqual("right", second.layout.side_of("tests"))
        self.assertFalse(second.is_shown("problems"))
        self.assertFalse(second.layout.side_is_open("left"))
        self.assertEqual(("tests",), second.shell.last["sides"]["right"])

    def test_every_change_is_kept_by_itself(self):
        first = self.widgets(FILES, PROBLEMS, TESTS)
        first.move("tests", "right")
        second = self.widgets(FILES, PROBLEMS, TESTS)
        second.load()
        self.assertEqual("right", second.layout.side_of("tests"))

    def test_a_widget_that_registers_after_the_load_takes_its_saved_place(self):
        first = self.widgets(FILES, PROBLEMS, TESTS, OUTLINE)
        first.move("outline", "right")
        first.hide("tests")
        first.save()
        second = self.widgets(FILES, PROBLEMS)
        second.load()
        second.register(TESTS)    # an extension's widget comes late
        second.register(OUTLINE)
        self.assertEqual("right", second.layout.side_of("outline"))
        self.assertFalse(second.is_shown("tests"))
        self.assertEqual(("problems",), second.shell.last["sides"]["bottom"])

    def test_a_pinned_widget_stays_where_it_is_even_if_the_saved_layout_says_otherwise(self):
        data = {"sides": {"right": ["files"], "bottom": ["problems"]}, "hidden": [], "collapsed": [], "top": {}}
        storage = Storage(self.project, self.config)
        storage.namespace("ui", "global").set("layout", data)
        widgets = self.widgets(FILES, PROBLEMS)
        widgets.load()
        self.assertEqual("left", widgets.layout.side_of("files"))

    def test_nothing_saved_is_not_a_failure(self):
        self.assertIsNone(self.widgets(FILES).load())

    def test_a_saved_layout_that_makes_no_sense_is_a_failure_and_changes_nothing(self):
        storage = Storage(self.project, self.config)
        storage.namespace("ui", "global").set("layout", ["not", "a", "layout"])
        widgets = self.widgets(FILES, PROBLEMS)
        self.assertIsInstance(widgets.load(), Failure)
        self.assertEqual("bottom", widgets.layout.side_of("problems"))

    def test_without_storage_saving_and_loading_are_failures(self):
        widgets = Widgets(Layout([FILES]))
        self.assertIsInstance(widgets.save(), Failure)
        self.assertIsInstance(widgets.load(), Failure)


if __name__ == "__main__":
    unittest.main()
