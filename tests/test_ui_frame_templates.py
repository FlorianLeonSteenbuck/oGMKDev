"""Code templates in the Howl editors of the frame, driven with real keys: Ctrl+Space shows the templates whose trigger begins
with the word before the cursor, beside the whole text of the selected one; Tab or Enter puts it in; Tab then goes from place
to place and places of the same name are edited together, each with a caret of its own.

The templates are the ones of the EditorConfig of the project (ogmkdev_template_<trigger>), which the frame sends to Howl when
a file opens. ``Editors.template_state`` tells what the popup and the places are doing. The Howl side has its own specs
(howl/spec/editing/templates_spec.moon, template_session_spec.moon, howl/spec/ui/template_popup_spec.moon); these tests prove
that the key, the templates of the frame and the editor work together.

Needs PyGObject with GTK 4, a display (run under xvfb-run), libhowl.so and xdotool; otherwise they are skipped.
"""

import shutil
import unittest

from tests.frame_support import FrameTestCase, GTK_AVAILABLE, SKIP_REASON, pump_until, send_keys, write

EDITORCONFIG = (
    "root = true\n"
    "\n"
    "[*]\n"
    "ogmkdev_template_log = log($0)\n"
    "ogmkdev_template_logger = logger.info(${message:message}, $0)\n"
    "ogmkdev_template_loop = for ${item:item} in ${items:items}:\\n    ${item}.run($0)\n"
    "ogmkdev_template_tag = <${tag:div}>$0</${tag}>\n"
)


@unittest.skipUnless(GTK_AVAILABLE and shutil.which("xdotool"), SKIP_REASON + " and xdotool")
class TemplateKeysTests(FrameTestCase):
    def open_text(self, text, column):
        """A frame with a file of ``text`` whose cursor is in ``column`` of its first line."""
        write(self.folder, ".editorconfig", EDITORCONFIG)
        path = write(self.folder, "notes.txt", text)
        frame = self.frame([path])
        self.focus(frame, path)
        frame.editors.command(f"cursor-goto-line 1:{column}")
        pump_until(lambda: False, timeout=0.4)
        return frame, path

    def state(self, frame, path):
        return frame.editors.template_state(path) or {}

    def wait_for(self, frame, path, key, value, timeout=5):
        self.assertTrue(pump_until(lambda: self.state(frame, path).get(key) == value, timeout=timeout),
                        f"{key} is {self.state(frame, path).get(key)!r}, not {value!r}")

    def text_is(self, frame, path, expected):
        self.assertTrue(pump_until(lambda: frame.editors.text(path) == expected, timeout=5),
                        f"the text is {frame.editors.text(path)!r}, not {expected!r}")

    def carets(self, frame):
        return (frame.editors.status() or {}).get("carets")

    def wait_for_carets(self, frame, count):
        self.assertTrue(pump_until(lambda: self.carets(frame) == count, timeout=5),
                        f"{count} carets expected, the editor has {self.carets(frame)}")

    # ---------------------------------------------------------------------------------------------- the popup

    def test_ctrl_space_shows_the_template_of_the_word_before_the_cursor_with_its_whole_text(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        # the shorter trigger first: log, loop, logger
        self.wait_for(frame, path, "popup", "log")
        self.assertEqual("log(│)", self.state(frame, path)["preview"])
        self.assertEqual("lo", frame.editors.text(path), "nothing is put in before a template is chosen")

    def test_the_preview_follows_the_selection(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down")
        self.wait_for(frame, path, "popup", "loop")
        self.assertEqual("for item in items:\n    item.run(│)", self.state(frame, path)["preview"])
        send_keys(frame, "Down")
        self.wait_for(frame, path, "popup", "logger")
        self.assertEqual("logger.info(message, │)", self.state(frame, path)["preview"])
        send_keys(frame, "Up")
        self.wait_for(frame, path, "popup", "loop")

    def test_the_popup_shows_only_the_templates_that_begin_with_the_word(self):
        frame, path = self.open_text("logg", 5)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "logger")
        send_keys(frame, "Down")  # there is no other template: the selection stays
        pump_until(lambda: False, timeout=0.3)
        self.assertEqual("logger", self.state(frame, path)["popup"])

    def test_no_popup_when_no_template_begins_with_the_word(self):
        frame, path = self.open_text("zz", 3)
        send_keys(frame, "ctrl+space")
        pump_until(lambda: False, timeout=0.6)
        self.assertIsNone(self.state(frame, path).get("popup"))
        self.assertEqual("zz", frame.editors.text(path))

    def test_escape_closes_the_popup_and_leaves_the_text(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Escape")
        self.wait_for(frame, path, "popup", None)
        self.assertEqual("lo", frame.editors.text(path))
        self.assertEqual(0, self.state(frame, path)["stops"])

    # -------------------------------------------------------------------------------------- putting it in

    def test_tab_puts_the_selected_template_in_and_leaves_the_cursor_where_the_template_says(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Tab")
        self.text_is(frame, path, "log()")
        self.wait_for(frame, path, "popup", None)
        send_keys(frame, "x")  # no places: the cursor is at $0
        self.text_is(frame, path, "log(x)")

    def test_enter_puts_the_selected_template_in(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Return")
        self.text_is(frame, path, "for item in items:\n    item.run()")
        self.wait_for(frame, path, "stops", 2)

    def test_a_second_ctrl_space_puts_the_template_in(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "ctrl+space")
        self.text_is(frame, path, "log()")

    def test_the_template_replaces_only_the_word_before_the_cursor(self):
        frame, path = self.open_text("a = lo", 7)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Tab")
        self.text_is(frame, path, "a = log()")

    # ------------------------------------------------------------------------------------------ the places

    def test_tab_goes_from_place_to_place_and_places_of_the_same_name_are_edited_together(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Tab")
        self.text_is(frame, path, "for item in items:\n    item.run()")

        # the first stop is the loop variable: two places, each with a caret, both selected
        self.wait_for(frame, path, "stop", 1)
        self.assertEqual(2, self.state(frame, path)["stops"])
        self.assertEqual(["item", "item"], self.state(frame, path)["places"])
        self.wait_for_carets(frame, 2)

        send_keys(frame, "r")
        self.text_is(frame, path, "for r in items:\n    r.run()")
        send_keys(frame, "o", "w")
        self.text_is(frame, path, "for row in items:\n    row.run()")

        # the next stop is the collection
        send_keys(frame, "Tab")
        self.wait_for(frame, path, "stop", 2)
        self.assertEqual(["items"], self.state(frame, path)["places"])
        self.wait_for_carets(frame, 1)
        send_keys(frame, "r", "o", "w", "s")
        self.text_is(frame, path, "for row in rows:\n    row.run()")

        # after the last place the cursor goes to $0 and the places end
        send_keys(frame, "Tab")
        self.wait_for(frame, path, "stops", 0)
        send_keys(frame, "1")
        self.text_is(frame, path, "for row in rows:\n    row.run(1)")

    def test_shift_tab_goes_back_to_the_previous_place(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Tab", "Tab")
        self.wait_for(frame, path, "stop", 2)
        send_keys(frame, "shift+Tab")
        self.wait_for(frame, path, "stop", 1)
        self.wait_for_carets(frame, 2)
        send_keys(frame, "z")
        self.text_is(frame, path, "for z in items:\n    z.run()")

    def test_escape_ends_the_places_where_the_cursor_is(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Tab")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "Escape")
        self.wait_for(frame, path, "stops", 0)
        self.wait_for_carets(frame, 1)
        self.assertEqual("for item in items:\n    item.run()", frame.editors.text(path))

    def test_a_variable_without_a_default_takes_the_default_of_its_name(self):
        frame, path = self.open_text("tag", 4)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "tag")
        send_keys(frame, "Tab")
        self.text_is(frame, path, "<div></div>")
        self.wait_for_carets(frame, 2)
        send_keys(frame, "p")
        self.text_is(frame, path, "<p></p>")
        send_keys(frame, "Tab")
        self.wait_for(frame, path, "stops", 0)
        send_keys(frame, "x")
        self.text_is(frame, path, "<p>x</p>")

    def test_the_lines_of_a_template_go_with_the_indentation_of_its_line(self):
        frame, path = self.open_text("    lo", 7)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Tab")
        self.text_is(frame, path, "    for item in items:\n        item.run()")
        self.assertEqual(["item", "item"], self.state(frame, path)["places"])
        send_keys(frame, "x")
        self.text_is(frame, path, "    for x in items:\n        x.run()")

    def test_a_modifier_on_its_own_does_not_close_the_popup(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Control_L", "shift")
        self.assertEqual("log", self.state(frame, path)["popup"])

    def test_a_letter_closes_the_popup_and_is_typed(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "g")
        self.wait_for(frame, path, "popup", None)
        self.text_is(frame, path, "log")

    def test_the_arrow_keys_close_the_popup(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Left")
        self.wait_for(frame, path, "popup", None)
        self.assertEqual("lo", frame.editors.text(path))

    def test_undo_takes_the_whole_template_out_in_one_step(self):
        frame, path = self.open_text("lo", 3)
        send_keys(frame, "ctrl+space")
        self.wait_for(frame, path, "popup", "log")
        send_keys(frame, "Down", "Tab")
        self.text_is(frame, path, "for item in items:\n    item.run()")
        frame.editors.command("editor-undo")
        self.text_is(frame, path, "lo")


if __name__ == "__main__":
    unittest.main()
