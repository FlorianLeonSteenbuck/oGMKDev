"""The TODO styles: every keyword of todos.STYLED_KEYWORDS has its own settings (text and background colour, bold, italic,
underline and strikethrough) under Colors / TODO, and the keywords without a style of their own share the standard one.
The styles reach the Howl editors through libhowl (howl_todo_styles). The editor test needs PyGObject with GTK 4, a display
(run under xvfb-run) and a libhowl.so built with howl_todo_styles.
"""

import unittest

from ogmkdev import settings as settings_module
from ogmkdev import todos
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase

BY_KEY = settings_module.SETTINGS_BY_KEY
FLAGS = ("bold", "italic", "underline", "strike_through")


def _defaults(key):
    return BY_KEY[key].default


class TodoStyleSettingsTests(unittest.TestCase):
    def test_the_standard_style_keeps_the_former_colours_under_other_keywords(self):
        self.assertEqual("#1E1B26", _defaults("ogmkdev_todo_color_text"))
        self.assertEqual("#F7D774", _defaults("ogmkdev_todo_color_background"))
        self.assertEqual("Colors / TODO / Other keywords", BY_KEY["ogmkdev_todo_color_text"].group)

    def test_every_keyword_has_its_own_style_settings_in_its_group(self):
        for keyword in todos.STYLED_KEYWORDS:
            prefix = settings_module.todo_style_prefix(keyword)
            for name in ("color_text", "color_background") + FLAGS:
                with self.subTest(keyword=keyword, setting=name):
                    self.assertEqual(f"Colors / TODO / {keyword}", BY_KEY[prefix + name].group)

    def test_the_flags_are_checkboxes_with_their_defaults(self):
        for name in FLAGS:
            self.assertEqual("bool", BY_KEY["ogmkdev_todo_" + name].kind)
        self.assertEqual(("true", "false", "false", "false"), tuple(_defaults("ogmkdev_todo_" + name) for name in FLAGS))
        self.assertEqual(("false", "true", "false", "false"),
                         tuple(_defaults("ogmkdev_todo_note_" + name) for name in FLAGS))

    def test_the_rows_for_howl_name_each_kind_with_its_style(self):
        rows = settings_module.todo_style_rows(_defaults)
        self.assertEqual(["todo", "todo-fixme", "todo-xxx", "todo-hack", "todo-todo", "todo-note"],
                         [row[0] for row in rows])
        self.assertEqual(("todo-note", "#1E1B26", "#A5D6FF", False, True, False, False), rows[-1])

    def test_a_changed_style_reaches_its_row_only(self):
        changed = {"ogmkdev_todo_fixme_color_background": "#00FF00", "ogmkdev_todo_fixme_underline": "true"}
        rows = settings_module.todo_style_rows(lambda key: changed.get(key, _defaults(key)))
        fixme = [row for row in rows if row[0] == "todo-fixme"][0]
        self.assertEqual(("#FFFFFF", "#00FF00", True, False, True, False), fixme[1:])  # FIXME is bold by default
        self.assertEqual(rows[0], settings_module.todo_style_rows(_defaults)[0])


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class TodoStyleFrameTests(FrameTestCase):
    def test_the_editors_take_the_todo_styles(self):
        frame = self.frame()
        changed = {"ogmkdev_todo_note_color_background": "#00FF00", "ogmkdev_todo_hack_strike_through": "true"}
        rows = settings_module.todo_style_rows(lambda key: changed.get(key, _defaults(key)))
        self.assertTrue(frame.editors.todo_styles(rows))


if __name__ == "__main__":
    unittest.main()
