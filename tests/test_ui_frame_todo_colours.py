"""The colours of the TODO words: the settings ogmkdev_todo_color_text and ogmkdev_todo_color_background reach the Howl
editors through libhowl (howl_todo_colours). Needs PyGObject with GTK 4 and a display (run under xvfb-run)."""

import unittest

from ogmkdev import settings as settings_module
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase


class TodoColourSettingsTests(unittest.TestCase):
    def test_the_todo_colours_are_settings_with_the_former_defaults(self):
        by_key = settings_module.SETTINGS_BY_KEY
        self.assertEqual("#1E1B26", by_key["ogmkdev_todo_color_text"].default)
        self.assertEqual("#F7D774", by_key["ogmkdev_todo_color_background"].default)
        self.assertEqual("Colors / TODO", by_key["ogmkdev_todo_color_text"].group)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TodoColourFrameTests(FrameTestCase):
    def test_the_editors_take_the_todo_colours(self):
        frame = self.frame()
        self.assertTrue(frame.editors.todo_colours("#102030", "#FFEE00"))


if __name__ == "__main__":
    unittest.main()
