"""CSS selectors and XPath expressions for elements: the four forms, made of names (tags, ids, classes, attributes) and never of
the place among the siblings.

The forms are checked against real engines (lxml, soupsieve) in test_selectors_engines.py."""

import re
import time

from ogmkdev import markup, selectors

SVG = ('<svg>\n  <defs>\n    <linearGradient id="grad"><stop offset="0"/></linearGradient>\n  </defs>\n'
       '  <rect id="box"/>\n  <use href="#box"/>\n</svg>\n')
LIST = "<ul>\n<li>a</li>\n<li>b</li>\n<li>c</li>\n</ul>"
PAGE = ('<html><body>\n<div id="main" class="page">\n<p class="item">one</p>\n'
        '<p class="item">two <b>bold</b></p>\n<section><p class="item">three</p></section>\n</div>\n'
        '<div class="page"><p>four</p></div>\n</body></html>')
FORM = ('<html><body>\n<nav class="menu"><a href="/a">A</a><a href="/b" class="active">B</a></nav>\n'
        '<form id="login" action="/go"><input type="text" name="user"><input type="password" name="pass">'
        '<button type="submit">Go</button></form>\n<ul><li>a</li><li>b</li><li>c</li></ul>\n'
        '<div class="a"><p class="x">1</p></div><div class="b"><p class="x">2</p></div>\n</body></html>')

DOCUMENTS = ((SVG, False), (LIST, True), (PAGE, True), (FORM, True))
FORMS = ("unique", "explicit", "implicit", "full")


def elements_of(text, html=False):
    found, error = markup.collect(text, html=html)
    assert error is None
    return found


def first(found, tag, **attributes):
    return next(e for e in found if e.tag == tag and all(e.attributes.get(k) == v for k, v in attributes.items()))


def all_forms():
    """(document, element, flavour, form, text) for every element of the documents."""
    for text, html in DOCUMENTS:
        found = elements_of(text, html=html)
        for element in found:
            for flavour, rendered in selectors.selectors(found, element.index).items():
                for form, rendered_text in rendered.items():
                    yield found, element, flavour, form, rendered_text


# ------------------------------------------------------------------------------------------------ no positions

def test_no_form_counts_siblings():
    seen = 0
    for _found, element, flavour, form, text in all_forms():
        seen += 1
        assert ":nth" not in text and ":first-child" not in text and ":last-child" not in text, (element.tag, form, text)
        assert not re.search(r"\[\s*\d+\s*\]|position\(\)|last\(\)|count\(", text), (element.tag, flavour, form, text)
    assert seen > 100


def test_the_elements_no_longer_know_their_place_among_the_siblings():
    element = elements_of(LIST, html=True)[1]
    assert not hasattr(element, "child_position") and not hasattr(element, "type_position")


# ------------------------------------------------------------------------------------------------ the forms

def test_rect_forms():
    found = elements_of(SVG)
    rect = first(found, "rect").index
    result = selectors.selectors(found, rect)
    assert result["css"] == {"unique": "#box", "explicit": "svg > rect", "implicit": "#box", "full": "svg > rect#box"}
    assert result["xpath"] == {"unique": "//rect[@id='box']", "explicit": "/svg/rect", "implicit": "//rect[@id='box']",
                               "full": "/svg/rect[@id='box']"}


def test_gradient_forms():
    found = elements_of(SVG)
    grad = first(found, "linearGradient").index
    css = selectors.variants(found, grad, "css")
    assert css["explicit"] == "svg > defs > linearGradient"
    assert css["full"] == "svg > defs > linearGradient#grad"
    assert selectors.variants(found, grad, "xpath")["explicit"] == "/svg/defs/linearGradient"
    assert selectors.variants(found, grad, "xpath")["full"] == "/svg/defs/linearGradient[@id='grad']"


def test_the_tag_alone_is_the_unique_form_when_the_document_has_one_such_element():
    found = elements_of(FORM, html=True)
    button = first(found, "button").index
    assert selectors.variants(found, button, "css")["unique"] == "button"
    assert selectors.variants(found, button, "xpath")["unique"] == "//button"


def test_an_attribute_tells_elements_of_the_same_tag_apart():
    found = elements_of(FORM, html=True)
    user = first(found, "input", name="user").index
    assert selectors.variants(found, user, "css")["unique"] == 'input[name="user"]'
    assert selectors.variants(found, user, "xpath")["unique"] == "//input[@name='user']"
    link = first(found, "a", href="/a").index
    assert selectors.variants(found, link, "css")["unique"] == 'a[href="/a"]'


def test_a_class_tells_elements_apart():
    found = elements_of(FORM, html=True)
    active = first(found, "a", href="/b").index
    assert selectors.variants(found, active, "css")["unique"] == ".active"
    assert selectors.variants(found, active, "xpath")["unique"] == (
        "//a[contains(concat(' ', normalize-space(@class), ' '), ' active ')]")


def test_an_ancestor_in_front_tells_elements_apart_that_look_the_same():
    found = elements_of(FORM, html=True)
    second = first(found, "p", **{"class": "x"}).index  # the p in div.a
    third = [e for e in found if e.tag == "p"][1].index  # the p in div.b
    assert selectors.variants(found, second, "css")["unique"] == ".a p"
    assert selectors.variants(found, third, "css")["unique"] == ".b p"
    assert selectors.variants(found, second, "xpath")["unique"] == "//div[contains(concat(' ', normalize-space(@class), ' '), ' a ')]//p"
    page = elements_of(PAGE, html=True)
    inner = [e for e in page if e.tag == "p" and e.classes == ("item",)][2]  # the p in the section
    assert selectors.variants(page, inner.index, "css")["unique"] == "section p"


def test_elements_that_look_the_same_cannot_be_told_apart_and_say_so():
    found = elements_of(LIST, html=True)
    for item in (e for e in found if e.tag == "li"):
        css = selectors.variants(found, item.index, "css")
        assert css["unique"] == "li" and css["explicit"] == "ul > li" and css["full"] == "ul > li"
        assert selectors.counts(found, item.index)["css"]["unique"] == 3
        assert selectors.counts(found, item.index)["xpath"]["full"] == 3
        labels = [label for label, _text in selectors.menu_items(found, item.index, "list.html:3:1")]
        assert "CSS unique:  li   (3 elements)" in labels
        assert "XPath explicit:  /ul/li   (3 elements)" in labels
    ul = first(found, "ul").index
    assert all("elements)" not in label for label, _text in selectors.menu_items(found, ul, "list.html:1:1")[:8])


def test_the_unique_form_is_as_close_to_one_element_as_the_names_get():
    found = elements_of(PAGE, html=True)
    items = [e for e in found if e.tag == "p" and e.classes == ("item",)]
    for item in items[:2]:  # the two p of div#main look the same
        assert selectors.variants(found, item.index, "css")["unique"] == "#main > p"
        assert selectors.counts(found, item.index)["css"]["unique"] == 2
    pages = [e for e in found if e.tag == "div"]
    assert selectors.counts(found, pages[1].index)["css"]["unique"] == 2


def test_implicit_form_uses_ids_and_classes_as_anchors():
    found = elements_of(PAGE, html=True)
    third = next(e for e in found if e.tag == "p" and e.classes == ("item",) and e.id == "")
    assert selectors.variants(found, third.index, "css")["implicit"] == "#main.page .item"
    assert selectors.variants(found, third.index, "xpath")["implicit"].startswith("//div[@id='main']")


def test_implicit_form_calls_an_element_without_id_and_class_by_its_attributes():
    found = elements_of(FORM, html=True)
    user = first(found, "input", name="user").index
    assert selectors.variants(found, user, "css")["implicit"] == '#login input[name="user"][type="text"]'
    use = first(elements_of(SVG), "use")
    assert selectors.variants(elements_of(SVG), use.index, "css")["implicit"] == 'use[href="#box"]'


def test_full_form_has_every_name_of_every_element_on_the_path():
    found = elements_of(FORM, html=True)
    user = first(found, "input", name="user").index
    assert selectors.variants(found, user, "css")["full"] == 'html > body > form#login[action="/go"] > input[name="user"][type="text"]'
    assert selectors.variants(found, user, "xpath")["full"] == (
        "/html/body/form[@id='login'][@action='/go']/input[@name='user'][@type='text']")


# ------------------------------------------------------------------------------------------------ invariants

def test_every_form_selects_its_element():
    for text, html in DOCUMENTS:
        found = elements_of(text, html=html)
        for element in found:
            for flavour in ("css", "xpath"):
                for form, steps in selectors.forms(found, element.index, flavour).items():
                    assert element.index in selectors.matching(found, steps), (element.tag, flavour, form)


def test_an_element_that_its_full_path_tells_apart_has_a_unique_form_that_selects_only_it():
    seen = 0
    for text, html in DOCUMENTS:
        found = elements_of(text, html=html)
        for element in found:
            many = selectors.counts(found, element.index)
            for flavour in ("css", "xpath"):
                assert many[flavour]["unique"] <= many[flavour]["full"], (element.tag, flavour)
                if many[flavour]["full"] == 1:
                    seen += 1
                    assert many[flavour]["unique"] == 1, (element.tag, flavour)
    assert seen > 30


# ------------------------------------------------------------------------------------------------ writing

def test_values_are_written_for_the_language_of_the_selector():
    text = ('<r><p title=\'say "hi"\' data-testid="t1">q</p><p title="it\'s" data-testid="t2">r</p>'
            '<p title="both \' and &quot;" data-testid="t3">s</p><p id="a.b" class="c:d e">z</p></r>')
    found = elements_of(text)
    quote, apostrophe, both, odd = [e.index for e in found if e.tag == "p"]
    assert selectors.variants(found, quote, "css")["unique"] == 'p[data-testid="t1"]'
    assert selectors.variants(found, quote, "css")["full"] == 'r > p[data-testid="t1"][title="say \\"hi\\""]'
    assert selectors.variants(found, quote, "xpath")["full"] == "/r/p[@data-testid='t1'][@title='say \"hi\"']"
    assert selectors.variants(found, apostrophe, "xpath")["full"] == "/r/p[@data-testid='t2'][@title=\"it's\"]"
    assert selectors.variants(found, both, "xpath")["full"] == (
        "/r/p[@data-testid='t3'][@title=concat('both ', \"'\", ' and \"')]")
    assert selectors.variants(found, odd, "css")["unique"] == "#a\\.b"
    assert selectors.variants(found, odd, "css")["implicit"] == "#a\\.b.c\\:d.e"
    assert selectors.variants(found, odd, "xpath")["unique"] == "//p[@id='a.b']"


def test_prefixed_tags_and_attributes_are_written_for_the_language():
    text = '<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform"><xsl:template match="/"/></xsl:stylesheet>'
    found = elements_of(text)
    template = first(found, "xsl:template").index
    assert selectors.variants(found, template, "css")["unique"] == "xsl\\:template"
    assert selectors.variants(found, template, "xpath")["unique"] == "//xsl:template"
    assert selectors.variants(found, template, "xpath")["full"] == "/xsl:stylesheet/xsl:template[@match='/']"


def test_css_ident_escapes_what_is_no_part_of_a_name():
    assert selectors.css_ident("plain-name_1") == "plain-name_1"
    assert selectors.css_ident("a.b") == "a\\.b"
    assert selectors.css_ident("a:b") == "a\\:b"
    assert selectors.css_ident("1a") == "\\31 a"
    assert selectors.css_ident("-1a") == "-\\31 a"
    assert selectors.css_ident("-") == "\\-"
    assert selectors.css_ident("naïve") == "naïve"


def test_style_namespaces_and_long_values_are_no_names():
    long_value = "M" + " 1 2" * 40
    found = elements_of('<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="u"><path style="fill:red" d="%s" name="p1"/></svg>' % long_value)
    path = first(found, "path")
    assert selectors.names_of(path) == [("name", "p1")]
    assert selectors.variants(found, path.index, "css")["full"] == 'svg > path[name="p1"]'


def test_the_best_names_come_first():
    found = elements_of('<a rel="x" title="t" data-testid="hook" href="/h" foo="f" aria-label="l" name="n">', html=True)
    assert [name for name, _value in selectors.names_of(found[0])] == [
        "data-testid", "name", "href", "title", "rel", "aria-label", "foo"]


# ------------------------------------------------------------------------------------------------ the menu

def test_element_under_the_cursor():
    found = elements_of(PAGE, html=True)
    line = PAGE.split("\n")[3]  # the line 4: <p class="item">two <b>bold</b></p>
    bold = markup.element_at(found, PAGE, 4, line.index("bold") + 2)
    assert bold is not None and bold.tag == "b"
    start_tag = markup.element_at(found, PAGE, 4, 2)
    assert start_tag is not None and start_tag.tag == "p"
    assert markup.element_at(found, PAGE, 1, 1).tag == "html"


def test_menu_items_copy_texts():
    found = elements_of(SVG)
    rect = first(found, "rect").index
    items = dict(selectors.menu_items(found, rect, "logo.svg:5:3"))
    assert items["Copy id:  box"] == "box"
    assert items["Copy tag:  rect"] == "rect"
    assert items["Copy location:  logo.svg:5:3"] == "logo.svg:5:3"
    assert "#box" in items.values()


def test_the_menu_copies_the_selector_without_the_note_about_the_number_of_elements():
    found = elements_of(LIST, html=True)
    item = first(found, "li").index
    items = selectors.menu_items(found, item, "list.html:2:1")
    assert ("CSS unique:  li   (3 elements)", "li") in items


# ------------------------------------------------------------------------------------------------ big documents

def test_a_big_document_of_look_alikes_is_not_slow():
    rows = []
    for group in range(40):
        rows.append(f'<section class="grp g{group % 3}">')
        for number in range(40):
            rows.append(f'<div class="row r a b c d e f g h" data-k="{number % 5}" title="t{number}">'
                        f'<span class="cell x y z" data-c="1">v{number}</span></div>')
        rows.append("</section>")
    found = elements_of("<html><body>\n" + "\n".join(rows) + "\n</body></html>", html=True)
    started = time.monotonic()
    for pick in (len(found) // 2, len(found) - 3):
        selectors.menu_items(found, pick, "big.html:1:1")
    assert time.monotonic() - started < 8, "the search for the unique form has to stay cheap when nothing tells the elements apart"
