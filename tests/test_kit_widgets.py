import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.widgets import SIDES, Layout, Widget


def sample():
    return Layout([
        Widget("files", "Files", "left", pinned=True, order=1),
        Widget("run", "Run", "left", order=2),
        Widget("hierarchy", "Hierarchy", "left", order=3),
        Widget("console", "Console", "bottom", order=1),
        Widget("problems", "Problems", "bottom", order=2),
        Widget("tests", "Tests", "bottom", order=3),
    ])


class WidgetLayoutTests(unittest.TestCase):
    def test_widgets_sit_on_their_default_side_in_order(self):
        layout = sample()
        self.assertEqual(("files", "run", "hierarchy"), layout.on("left"))
        self.assertEqual(("console", "problems", "tests"), layout.on("bottom"))
        self.assertEqual((), layout.on("right"))

    def test_a_name_that_is_taken_or_a_side_that_does_not_exist_is_refused(self):
        layout = sample()
        self.assertIsInstance(layout.add(Widget("files", "Again")), Failure)
        self.assertIsInstance(layout.add(Widget("x", "X", side="top")), Failure)

    def test_a_widget_moves_to_another_side_at_a_place(self):
        layout = sample()
        self.assertEqual("right", layout.move("run", "right"))
        self.assertEqual(("run",), layout.on("right"))
        self.assertEqual(("files", "hierarchy"), layout.on("left"))
        layout.move("problems", "left", 1)
        self.assertEqual(("files", "problems", "hierarchy"), layout.on("left"))

    def test_the_right_side_takes_a_widget_though_it_is_empty(self):
        layout = sample()
        self.assertFalse(layout.side_is_open("right"))
        self.assertIn("right", layout.accepts("tests"))  # an empty side is a drop target
        layout.move("tests", "right")
        self.assertTrue(layout.side_is_open("right"))

    def test_a_pinned_widget_stays_on_its_side(self):
        layout = sample()
        self.assertFalse(layout.can_move("files"))
        self.assertEqual((), layout.accepts("files"))
        self.assertIsInstance(layout.move("files", "bottom"), Failure)
        self.assertIsInstance(layout.move("files", "window"), Failure)
        self.assertEqual("left", layout.side_of("files"))
        # it can be put in another place on its own side
        self.assertEqual("left", layout.reorder("files", 2))
        self.assertEqual(("run", "hierarchy", "files"), layout.on("left"))

    def test_an_unknown_widget_or_side_is_refused(self):
        layout = sample()
        self.assertIsInstance(layout.move("nothing", "left"), Failure)
        self.assertIsInstance(layout.move("run", "top"), Failure)

    def test_a_widget_can_be_hidden_and_shown_again_in_its_place(self):
        layout = sample()
        self.assertTrue(layout.hide("problems"))
        self.assertFalse(layout.hide("problems"))
        self.assertFalse(layout.is_shown("problems"))
        self.assertEqual(("console", "tests"), layout.shown_on("bottom"))
        self.assertEqual(("console", "problems", "tests"), layout.on("bottom"))  # its place is kept
        self.assertTrue(layout.show("problems"))
        self.assertEqual(("console", "problems", "tests"), layout.shown_on("bottom"))
        self.assertEqual("problems", layout.top_of("bottom"))  # shown, it is on top

    def test_a_pinned_widget_can_be_hidden(self):
        layout = sample()
        layout.hide("files")
        self.assertFalse(layout.is_shown("files"))
        self.assertEqual("left", layout.side_of("files"))

    def test_toggle(self):
        layout = sample()
        self.assertFalse(layout.toggle("tests"))
        self.assertTrue(layout.toggle("tests"))

    def test_the_top_widget_follows_hiding_and_selecting(self):
        layout = sample()
        self.assertEqual("console", layout.top_of("bottom"))
        self.assertTrue(layout.select("tests"))
        self.assertEqual("tests", layout.top_of("bottom"))
        layout.hide("tests")
        self.assertEqual("console", layout.top_of("bottom"))
        self.assertFalse(layout.select("tests"))  # hidden: it cannot be on top
        for name in ("console", "problems"):
            layout.hide(name)
        self.assertIsNone(layout.top_of("bottom"))

    def test_a_side_can_be_collapsed_and_opens_with_a_shown_widget(self):
        layout = sample()
        layout.collapse("bottom")
        self.assertFalse(layout.side_is_open("bottom"))
        self.assertEqual(("console", "problems", "tests"), layout.shown_on("bottom"))  # the widgets are as they were
        layout.expand("bottom")
        self.assertTrue(layout.side_is_open("bottom"))
        layout.collapse("bottom")
        layout.show("tests")
        self.assertTrue(layout.side_is_open("bottom"))  # showing a widget opens its side

    def test_a_widget_in_a_window_is_on_no_side(self):
        layout = sample()
        layout.move("tests", "window")
        self.assertEqual(("tests",), layout.on("window"))
        self.assertNotIn("tests", layout.on("bottom"))

    def test_reset_puts_everything_back(self):
        layout = sample()
        layout.move("run", "right")
        layout.move("tests", "left", 0)
        layout.hide("console")
        layout.collapse("left")
        layout.reset()
        self.assertEqual(sample().on("left"), layout.on("left"))
        self.assertEqual(sample().on("bottom"), layout.on("bottom"))
        self.assertTrue(layout.is_shown("console"))
        self.assertTrue(layout.side_is_open("left"))

    def test_the_snapshot_restores_the_layout(self):
        layout = sample()
        layout.move("run", "right")
        layout.move("tests", "left", 0)
        layout.hide("console")
        layout.collapse("right")
        layout.select("problems")
        data = layout.snapshot()
        other = sample()
        self.assertIsNone(other.restore(data))
        self.assertEqual(layout.on("left"), other.on("left"))
        self.assertEqual(layout.on("right"), other.on("right"))
        self.assertEqual(layout.on("bottom"), other.on("bottom"))
        self.assertFalse(other.is_shown("console"))
        self.assertFalse(other.side_is_open("right"))
        self.assertEqual("problems", other.top_of("bottom"))

    def test_restoring_keeps_a_pinned_widget_where_it_belongs_and_skips_strangers(self):
        layout = sample()
        data = layout.snapshot()
        data["sides"]["bottom"].insert(0, "files")        # a pinned widget claimed for another side
        data["sides"]["right"] = ["ghost", "run"]          # a widget that does not exist
        self.assertIsNone(layout.restore(data))
        self.assertEqual("left", layout.side_of("files"))
        self.assertEqual(("run",), layout.on("right"))

    def test_a_widget_that_was_in_a_window_comes_back_to_its_default_side(self):
        layout = sample()
        layout.move("tests", "window")
        other = sample()
        other.move("tests", "window")
        other.restore(layout.snapshot())
        self.assertEqual("bottom", other.side_of("tests"))

    def test_a_snapshot_of_another_shape_is_refused(self):
        self.assertIsInstance(sample().restore([1, 2]), Failure)
        self.assertIsInstance(sample().restore({"sides": 3}), Failure)

    def test_remove_and_describe(self):
        layout = sample()
        self.assertTrue(layout.remove("tests"))
        self.assertFalse(layout.remove("tests"))
        self.assertNotIn("tests", layout)
        layout.hide("run")
        text = "\n".join(layout.describe())
        self.assertIn("files*!", text)
        self.assertIn("run(hidden)", text)
        self.assertTrue(set(SIDES) <= {line.split()[0] for line in layout.describe()})


if __name__ == "__main__":
    unittest.main()
