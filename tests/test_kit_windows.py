import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.windows import Geometry, Window, Windows


class WindowsTests(unittest.TestCase):
    def test_a_window_opens_with_its_default_geometry(self):
        windows = Windows()
        window = Window("main", "oGMKDev", "main", default=Geometry(width=1500, height=900))
        self.assertEqual(window, windows.open(window))
        self.assertTrue(windows.is_open("main"))
        self.assertEqual("main", windows.main())
        self.assertEqual(1500, windows.geometry("main").width)

    def test_a_name_that_is_open_a_second_main_window_or_an_unknown_kind_is_refused(self):
        windows = Windows()
        windows.open(Window("main", kind="main"))
        self.assertIsInstance(windows.open(Window("main", kind="tool")), Failure)
        self.assertIsInstance(windows.open(Window("other", kind="main")), Failure)
        self.assertIsInstance(windows.open(Window("x", kind="sheet")), Failure)

    def test_the_geometry_is_remembered_after_the_window_closed(self):
        windows = Windows()
        windows.open(Window("tools", kind="tool"))
        windows.set_geometry("tools", Geometry(10, 20, 500, 300))
        self.assertTrue(windows.close("tools"))
        self.assertFalse(windows.close("tools"))
        self.assertFalse(windows.is_open("tools"))
        windows.open(Window("tools", kind="tool"))
        self.assertEqual(Geometry(10, 20, 500, 300), windows.geometry("tools"))

    def test_a_geometry_given_to_open_wins(self):
        windows = Windows()
        windows.set_geometry("w", Geometry(1, 1, 100, 100))
        windows.open(Window("w"), Geometry(2, 2, 200, 200))
        self.assertEqual(200, windows.geometry("w").width)

    def test_names_by_kind_and_the_modal_window(self):
        windows = Windows()
        windows.open(Window("main", kind="main"))
        windows.open(Window("t1", kind="tool"))
        windows.open(Window("ask", kind="dialog", modal=True))
        windows.open(Window("ask2", kind="dialog", modal=True))
        self.assertEqual(["t1"], windows.names("tool"))
        self.assertEqual(["main", "t1", "ask", "ask2"], windows.names())
        self.assertEqual("ask2", windows.modal())
        windows.close("ask2")
        self.assertEqual("ask", windows.modal())

    def test_resize_needs_a_known_window_and_a_size(self):
        windows = Windows()
        windows.open(Window("w"))
        self.assertTrue(windows.resize("w", 640, 480))
        self.assertEqual((640, 480), (windows.geometry("w").width, windows.geometry("w").height))
        self.assertFalse(windows.resize("w", 0, 10))
        self.assertFalse(windows.resize("ghost", 10, 10))

    def test_the_snapshot_restores_the_geometries(self):
        windows = Windows()
        windows.open(Window("a"))
        windows.set_geometry("a", Geometry(5, 6, 700, 500, True))
        other = Windows()
        self.assertIsNone(other.restore(windows.snapshot()))
        self.assertEqual(Geometry(5, 6, 700, 500, True), other.geometry("a"))

    def test_a_geometry_of_another_shape_is_skipped_and_a_snapshot_of_another_shape_refused(self):
        windows = Windows()
        self.assertIsNone(windows.restore({"geometry": {"ok": [1, 2, 300, 200, False], "bad": [1, 2], "zero": [0, 0, 0, 5, False]}}))
        self.assertIsNotNone(windows.geometry("ok"))
        self.assertIsNone(windows.geometry("bad"))
        self.assertIsNone(windows.geometry("zero"))
        self.assertIsInstance(windows.restore("x"), Failure)

    def test_describe_lists_the_open_windows(self):
        windows = Windows()
        windows.open(Window("main", kind="main", default=Geometry(width=1500, height=900)))
        windows.open(Window("ask", kind="dialog", modal=True))
        lines = windows.describe()
        self.assertIn("1500x900", lines[0])
        self.assertIn("modal", lines[1])


if __name__ == "__main__":
    unittest.main()
