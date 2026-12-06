"""The selectors and expressions of ogmkdev.selectors, run by real engines: every form that the module writes for every element of
some documents is evaluated by lxml (XPath) and by soupsieve (CSS), and has to select what the module says it selects (the same
number of elements, the element among them). This is what keeps the writing (quotes, escapes, combinators) honest.

Needs lxml and beautifulsoup4 (with soupsieve); skipped without them."""

import unittest

from ogmkdev import markup, selectors
from tests.test_selectors import FORM, PAGE, SVG

try:
    from bs4 import BeautifulSoup
    from lxml import etree
    from lxml import html as lxml_html

    ENGINES = True
except ImportError:  # pragma: no cover - reported as a skip
    ENGINES = False

TRICKY = ('<html><body>\n<p title=\'say "hi"\' data-testid="t1">q</p><p title="it\'s" data-testid="t2">r</p>\n'
          '<p title="both \' and &quot;" data-testid="t3">s</p>\n<div id="a.b" class="c:d e"><span class="c:d">z</span></div>\n'
          '<div id="1x" class="9"><span class="-">y</span></div>\n</body></html>')

MARK = ' data-ogm-target="1"'


def marked(text, element):
    """The text with an attribute in the start tag of the element, which tells the engine's answer which one it is."""
    index, quote = element.start, None
    while index < len(text):
        char = text[index]
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == ">":
            break
        index += 1
    if text[index - 1] == "/":
        index -= 1
    return text[:index] + MARK + text[index:]


@unittest.skipUnless(ENGINES, "needs lxml and beautifulsoup4")
class EngineTests(unittest.TestCase):
    def check(self, text, html):
        found, error = markup.collect(text, html=html)
        self.assertIsNone(error)
        checked = 0
        for element in found:
            source = marked(text, element)
            tree = lxml_html.document_fromstring(source) if html else etree.fromstring(source.encode())
            soup = BeautifulSoup(source, "html.parser" if html else "xml")
            for flavour in ("xpath", "css"):
                for form, steps in selectors.forms(found, element.index, flavour).items():
                    ours = len(selectors.matching(found, steps))
                    if flavour == "xpath":
                        written = selectors.render_xpath(steps)
                        got = tree.xpath(written)
                    else:
                        written = selectors.render_css(steps)
                        got = soup.select(written)
                    where = (element.tag, element.line, flavour, form, written)
                    self.assertEqual(ours, len(got), where)
                    self.assertEqual(1, sum(1 for node in got if node.get("data-ogm-target")), where)
                    checked += 1
        self.assertEqual(8 * len(found), checked, "four forms in two families for every element")

    def test_svg_as_xml(self):
        self.check(SVG, html=False)

    def test_a_page_as_html(self):
        self.check(PAGE, html=True)

    def test_a_form_as_html(self):
        self.check(FORM, html=True)

    def test_quotes_and_names_that_need_escapes(self):
        self.check(TRICKY, html=True)


if __name__ == "__main__":
    unittest.main()
