"""The element menu of the frame (Ctrl+right-click on an element of an XML, SVG or HTML file): its CSS selectors and XPath
expressions are made of names (tag, id, classes, attributes) and never of the place among the siblings, and a form that selects
more than the element says how many. The selectors themselves are tested in test_selectors.py and test_selectors_engines.py.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise they are skipped.
"""

import unittest

from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, write

PAGE = (
    "<ul>\n"                                    # 1
    "<li>a</li>\n"                              # 2
    "<li id=\"second\" class=\"b\">b</li>\n"    # 3
    "<li>c</li>\n"                              # 4
    "</ul>\n"                                   # 5
)


def labels_of(model):
    return [model.get_item_attribute_value(index, "label", None).get_string() for index in range(model.get_n_items())]


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ElementMenuTests(FrameTestCase):
    def menu_at(self, line, column):
        """The labels of the element menu for the element at a line and column of ``page.html``."""
        path = write(self.folder, "page.html", PAGE)
        frame = self.frame([path])
        self.wait_for_file(frame, path)
        self.focus(frame, path)
        frame.editors.command(f"cursor-goto-line {line}:{column}")
        self.assertTrue(pump_until(lambda: (frame.editors.status() or {}).get("line") == line, timeout=5))
        frame.show_xml_menu(40, 40)
        try:
            pump_until(lambda: False, timeout=0.3)
            return labels_of(frame._xml_popover.get_menu_model()), list(frame._xml_texts)
        finally:
            frame._xml_popover.popdown()  # a popup that is still shown when the window is closed makes GDK complain
            pump_until(lambda: False, timeout=0.2)

    def test_an_element_with_an_id_is_found_by_it(self):
        labels, copied = self.menu_at(3, 6)
        self.assertIn("CSS unique:  #second", labels)
        self.assertIn("XPath unique:  //li[@id='second']", labels)
        self.assertIn("CSS full:  ul > li#second.b", labels)
        self.assertIn("#second", copied)

    def test_no_selector_of_the_menu_counts_siblings(self):
        for line in (2, 3, 4):
            labels, copied = self.menu_at(line, 4)
            for text in labels + copied:
                self.assertNotIn(":nth", text)
                self.assertNotRegex(text, r"\[\s*\d+\s*\]")

    def test_elements_that_look_the_same_are_told_by_their_number(self):
        labels, copied = self.menu_at(2, 4)
        self.assertIn("CSS unique:  li   (3 elements)", labels)
        self.assertIn("XPath explicit:  /ul/li   (3 elements)", labels)
        self.assertIn("li", copied, "a click copies the selector, not the note")
        self.assertNotIn("CSS unique:  li   (3 elements)", copied)


if __name__ == "__main__":
    unittest.main()
