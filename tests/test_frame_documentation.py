"""The documentation of the words that the index declares, as toasts (``ogmkdev/frame/documentation.py``): the short one while the
mouse rests on a word, the whole one when it stays, and the way on to the types a comment names, walked with a ``Trail``.

Without a window; the same with a real mouse in a frame is in test_ui_frame_toasts.py.
"""

import os
import tempfile
import unittest

from ogmkdev import htmldoc
from ogmkdev.frame.documentation import MAX_LINKS, Documentation, place_of, signature_of, tag_line, type_names
from ogmkdev.index import Symbol
from ogmkdev.kit.interact import Trail

CART = """<?php

namespace Shop;

/**
 * A shopping cart.
 *
 * It holds the lines of an order and adds them up.
 *
 * @see Order
 */
class Cart extends Basket implements Countable
{
    /**
     * Adds up the lines.
     *
     * @param Line $line the line to add
     * @param int $times how often
     * @return ?Money the new total
     * @throws EmptyCart when nothing is in
     */
    public function total(Line $line, int $times): ?Money
    {
        return null;
    }

    public function count(): int
    {
        return 0;
    }
}
"""
MONEY = """<?php

namespace Shop;

/** An amount of money. */
final class Money
{
}
"""
TOOLS = '''"""Tools of the shop."""


def ship(order, *, fast=False):
    """Sends an order.

    Args:
        order (Order): what is sent
        fast (bool): by air

    Returns:
        Parcel: what was sent
    """
    return None
'''


def line_of(text, needle):
    return next(number for number, line in enumerate(text.splitlines(), 1) if needle in line)


def words(toast):
    """The words of the text of a toast that lead on, as they stand in it."""
    return [toast.body[ref.start:ref.stop] for ref in toast.refs]


class Navigator:
    def __init__(self):
        self.opened, self.beside, self.usages = [], [], []

    def open_place(self, path, line=0, column=0):
        self.opened.append((path, line, column))

    def open_beside(self, path, line=0, column=0):
        self.beside.append((path, line, column))

    def find_usages_of(self, name):
        self.usages.append(name)


class DocumentationCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.cart_file = self.write("Cart.php", CART)
        self.money_file = self.write("Money.php", MONEY)
        self.tools_file = self.write("tools.py", TOOLS)
        self.cart = Symbol("Shop\\Cart", "class", self.cart_file, line_of(CART, "class Cart"), 7,
                           supertypes=("Basket", "Countable"))
        self.total = Symbol("Shop\\Cart::total", "method", self.cart_file, line_of(CART, "function total"), 21,
                            container="Shop\\Cart")
        self.count = Symbol("Shop\\Cart::count", "method", self.cart_file, line_of(CART, "function count"), 21,
                            container="Shop\\Cart")
        self.money = Symbol("Shop\\Money", "class", self.money_file, line_of(MONEY, "final class"), 13)
        self.line = Symbol("Shop\\Line", "class", os.path.join(self.folder, "Line.php"), 4, 7)
        self.basket = Symbol("Shop\\Basket", "class", os.path.join(self.folder, "Basket.php"), 3, 7)
        self.order = Symbol("Shop\\Order", "class", os.path.join(self.folder, "Order.php"), 3, 7)
        self.ship = Symbol("ship", "function", self.tools_file, line_of(TOOLS, "def ship"), 5)
        self.known = {"money": [self.money], "line": [self.line], "basket": [self.basket], "order": [self.order],
                      "cart": [self.cart]}
        self.navigator = Navigator()
        self.docs = Documentation(lambda name: self.known.get(name.rsplit("\\", 1)[-1].lower(), []), self.navigator)

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path


class NamesTests(unittest.TestCase):
    def test_a_type_names_what_is_declared_and_not_the_words_of_the_language(self):
        self.assertEqual(["Shop\\Cart"], type_names("?\\Shop\\Cart|null"))
        self.assertEqual(["Cart"], type_names("array<string, Cart>"))
        self.assertEqual(["Cart"], type_names("Cart[]"))
        self.assertEqual(["Line", "Money"], type_names("Line|Money|Line|int|string|void|static|self|mixed"))
        self.assertEqual([], type_names("int|string"))
        self.assertEqual([], type_names(""))
        self.assertEqual(["Cart::total"], type_names("Cart::total()"))

    def test_the_declaration_is_one_line_without_its_brace_and_not_longer_than_a_title(self):
        entry = htmldoc.Entry(Symbol("f", "function", "/f.php", 1, 1), "   public  function  f(int $a)   {", None)
        self.assertEqual("public function f(int $a)", signature_of(entry))
        long = htmldoc.Entry(Symbol("f", "function", "/f.php", 1, 1), "function f(" + "$a, " * 80 + ")", None)
        self.assertLessEqual(len(signature_of(long)), 140)
        self.assertTrue(signature_of(long).endswith("…"))

    def test_a_tag_is_a_line_of_its_parts(self):
        self.assertEqual("@param Line $line the line to add", tag_line(htmldoc.Tag("param", "Line", "$line", "the line to add")))
        self.assertEqual("@return", tag_line(htmldoc.Tag("return")))

    def test_a_target_that_names_a_place_is_split_and_an_address_is_not(self):
        self.assertEqual(("/p/src/Cart.php", 5), place_of("/p/src/Cart.php:5"))
        self.assertIsNone(place_of("https://example.org:8080"))
        self.assertIsNone(place_of("/p/src/Cart.php"))
        self.assertIsNone(place_of(""))


class ShortTests(DocumentationCase):
    def test_it_is_the_declaration_and_the_first_sentence_of_the_comment(self):
        toast = self.docs.short("total", [self.total])
        self.assertEqual("doc", toast.kind)
        self.assertEqual("public function total(Line $line, int $times): ?Money", toast.title)
        self.assertEqual("Adds up the lines.", toast.body)
        self.assertEqual((), toast.links)

    def test_a_class_has_the_summary_of_its_own_comment(self):
        toast = self.docs.short("Cart", [self.cart])
        self.assertEqual("class Cart extends Basket implements Countable", toast.title)
        self.assertEqual("A shopping cart.", toast.body)

    def test_a_declaration_without_a_comment_has_the_declaration_only(self):
        toast = self.docs.short("count", [self.count])
        self.assertEqual("public function count(): int", toast.title)
        self.assertEqual("", toast.body)

    def test_a_python_function_has_the_first_sentence_of_its_docstring(self):
        toast = self.docs.short("ship", [self.ship])
        self.assertEqual("def ship(order, *, fast=False)", toast.title)
        self.assertEqual("Sends an order.", toast.body)

    def test_a_file_that_is_gone_leaves_the_name_of_the_symbol(self):
        gone = Symbol("Shop\\Gone", "class", os.path.join(self.folder, "Gone.php"), 3, 1)
        toast = self.docs.short("Gone", [gone])
        self.assertEqual(("Shop\\Gone", ""), (toast.title, toast.body))

    def test_several_declarations_are_counted_and_listed_with_where(self):
        toast = self.docs.short("total", [self.total, self.count])
        self.assertEqual("2 definitions of total", toast.title)
        self.assertEqual([f"method Shop\\Cart::total   Cart.php:{self.total.line}",
                          f"method Shop\\Cart::count   Cart.php:{self.count.line}"], toast.body.split("\n"))

    def test_a_long_list_is_cut_and_says_how_many_more(self):
        many = [Symbol(f"Shop\\C{n}", "class", self.cart_file, n + 1, 1) for n in range(11)]
        rows = self.docs.short("C", many).body.split("\n")
        self.assertEqual(9, len(rows))
        self.assertEqual("… and 3 more", rows[-1])

    def test_a_word_without_declarations_has_no_toast(self):
        self.assertIsNone(self.docs.short("nothing", []))
        self.assertIsNone(self.docs.whole("nothing", []))


class WholeTests(DocumentationCase):
    def test_it_is_the_whole_comment_and_says_where_the_declaration_is(self):
        toast = self.docs.whole("total", [self.total])
        self.assertEqual("public function total(Line $line, int $times): ?Money", toast.title)
        self.assertEqual(["Adds up the lines.",
                          "@param Line $line the line to add\n@param int $times how often\n@return ?Money the new total\n"
                          "@throws EmptyCart when nothing is in",
                          f"method · Cart.php:{self.total.line}"], toast.body.split("\n\n"))

    def test_the_description_comes_between_the_first_sentence_and_the_tags(self):
        body = self.docs.whole("Cart", [self.cart]).body.split("\n\n")
        self.assertEqual(["A shopping cart.", "It holds the lines of an order and adds them up."], body[:2])
        self.assertEqual("@see Order", body[2])

    def test_the_types_of_the_comment_that_the_index_knows_are_words_that_lead_on(self):
        toast = self.docs.whole("total", [self.total])
        self.assertEqual(["Line", "Money"], words(toast), "EmptyCart and int are not declared here")
        self.assertEqual([f"{self.line.file}:4", f"{self.money.file}:{self.money.line}"], [ref.link.target for ref in toast.refs])
        self.assertEqual((), toast.links, "a method that extends nothing has no links of its own")

    def test_the_supertypes_of_the_declaration_are_the_links_and_the_see_of_the_comment_a_word(self):
        cart = self.docs.whole("Cart", [self.cart])
        self.assertEqual(["Order"], words(cart), "@see names a type")
        self.assertEqual(["Basket"], [link.label for link in cart.links], "Countable is unknown")

    def test_a_word_that_leads_on_stands_where_the_tag_has_it(self):
        toast = self.docs.whole("total", [self.total])
        line = next(ref for ref in toast.refs if toast.body[ref.start:ref.stop] == "Line")
        self.assertEqual("@param ", toast.body[line.start - len("@param "):line.start])
        money = next(ref for ref in toast.refs if toast.body[ref.start:ref.stop] == "Money")
        self.assertEqual("@return ?", toast.body[money.start - len("@return ?"):money.start], "the ? is not part of the name")

    def test_the_words_that_lead_on_are_in_order_and_inside_the_text(self):
        for toast in (self.docs.whole("total", [self.total]), self.docs.whole("Cart", [self.cart]),
                      self.docs.short("Cart", [self.cart])):
            at = 0
            for ref in toast.refs:
                self.assertTrue(at <= ref.start < ref.stop <= len(toast.body), (ref, toast.body))
                at = ref.stop

    def test_it_does_not_lead_on_to_itself(self):
        self.write("Selfish.php", "<?php\n\n/**\n * About {@link Selfish} and {@link Order}.\n */\nclass Selfish {}\n")
        selfish = Symbol("Selfish", "class", os.path.join(self.folder, "Selfish.php"), 6, 1)
        self.known["selfish"] = [selfish]
        toast = self.docs.whole("Selfish", [selfish])
        self.assertEqual(["Order"], words(toast))
        self.assertIn("About Selfish and Order.", toast.body)

    def test_a_member_that_is_not_known_leads_to_its_class(self):
        self.write("Gone.php", "<?php\n\n/**\n * @see Cart::count()\n */\nclass Gone {}\n")
        gone = Symbol("Shop\\Gone", "class", os.path.join(self.folder, "Gone.php"), 6, 1)
        toast = self.docs.whole("Gone", [gone])
        self.assertEqual(["Cart::count"], words(toast))
        self.assertEqual(f"{self.cart_file}:{self.cart.line}", toast.refs[0].link.target)

    def test_a_comment_that_names_very_many_types_has_a_word_for_each(self):
        names = [f"T{number}" for number in range(MAX_LINKS + 5)]
        text = "<?php\n/**\n" + "".join(f" * @param {name} $a\n" for name in names) + " */\nfunction f() {}\n"
        path = self.write("many.php", text)
        for name in names:
            self.known[name.lower()] = [Symbol(name, "class", path, 1, 1)]
        toast = self.docs.whole("f", [Symbol("f", "function", path, line_of(text, "function f"), 1)])
        self.assertEqual(names, words(toast))

    def test_very_many_supertypes_lead_to_a_few(self):
        names = [f"S{number}" for number in range(MAX_LINKS + 5)]
        for name in names:
            self.known[name.lower()] = [Symbol(name, "class", self.money_file, 1, 1)]
        many = Symbol("Shop\\Many", "class", self.money_file, line_of(MONEY, "final class"), 1, supertypes=tuple(names))
        self.assertEqual(MAX_LINKS, len(self.docs.whole("Many", [many]).links))

    def test_the_actions_go_to_the_declaration_open_it_beside_and_find_its_usages(self):
        toast = self.docs.whole("total", [self.total])
        self.assertEqual(["Go to Declaration", "Open Beside", "Find Usages"], [action.label for action in toast.actions])
        for action in toast.actions:
            action.run()
        place = (self.cart_file, self.total.line, 21)
        self.assertEqual([place], self.navigator.opened)
        self.assertEqual([place], self.navigator.beside)
        self.assertEqual(["total"], self.navigator.usages, "the member, as the index lists its usages")

    def test_several_declarations_lead_to_the_whole_of_each(self):
        toast = self.docs.whole("total", [self.total, self.count])
        self.assertEqual("2 definitions of total", toast.title)
        self.assertEqual(2, len(toast.links))
        trail = Trail(toast)
        second = trail.follow(toast.links[1])
        self.assertEqual("public function count(): int", second.title)
        self.assertEqual(f"{self.cart_file}:{self.count.line}", toast.links[1].target)

    def test_a_python_docstring_has_its_sections_as_tags(self):
        toast = self.docs.whole("ship", [self.ship])
        self.assertIn("@param Order order what is sent\n@param bool fast by air\n@return Parcel: what was sent", toast.body)
        self.assertEqual(["Order"], words(toast), "Order is declared, Parcel and bool are not")


class ClickThroughTests(DocumentationCase):
    def ref_to(self, toast, word):
        return next(ref.link for ref in toast.refs if toast.body[ref.start:ref.stop] == word)

    def test_a_word_goes_on_to_the_documentation_of_the_type_and_the_trail_goes_back(self):
        first = self.docs.whole("total", [self.total])
        trail = Trail(first)
        second = trail.follow(self.ref_to(first, "Money"))
        self.assertEqual("final class Money", second.title)
        self.assertIn("An amount of money.", second.body)
        self.assertTrue(trail.can_back)
        self.assertEqual(first, trail.back())
        self.assertEqual(second, trail.forward())

    def test_the_next_toast_is_made_when_the_word_is_followed(self):
        read = []

        def reader(symbol):
            read.append(symbol.name)
            return htmldoc.entry_of(symbol)

        docs = Documentation(lambda name: self.known.get(name.lower(), []), self.navigator, reader)
        toast = docs.whole("total", [self.total])
        self.assertEqual(["Shop\\Cart::total"], read, "the file of the declaration is read, not those of the types it leads to")
        Trail(toast).follow(toast.refs[1].link)
        self.assertEqual(["Shop\\Cart::total", "Shop\\Money"], read)

    def test_the_types_of_the_next_toast_lead_further(self):
        first = self.docs.whole("Cart", [self.cart])
        trail = Trail(first)
        basket = trail.follow(next(link for link in first.links if link.label == "Basket"))
        self.assertIsNotNone(basket)
        self.assertEqual(2, len(trail.history()))

    def test_an_see_leads_to_the_documentation_of_what_it_names(self):
        first = self.docs.whole("Cart", [self.cart])
        trail = Trail(first)
        order = trail.follow(self.ref_to(first, "Order"))
        self.assertEqual("Shop\\Order", order.title, "the file of Order is not there: the name of the declaration is what is left")
        self.assertEqual(first, trail.back())


class ReferenceTests(DocumentationCase):
    def doc(self, text, *known):
        """The whole toast of a function whose comment is ``text``, for a file in which it is."""
        source = "<?php\n/**\n" + "".join(f" * {line}\n" for line in text.split("\n")) + " */\nfunction f() {}\n"
        path = self.write("f.php", source)
        return self.docs.whole("f", [Symbol("f", "function", path, line_of(source, "function f"), 1)])

    def test_an_address_leads_to_the_browser_and_has_no_next_toast(self):
        toast = self.doc("Sends.\n\n@see https://example.com/cart.")
        ref = toast.refs[0]
        self.assertEqual("https://example.com/cart.", toast.body[ref.start:ref.stop])
        self.assertEqual("https://example.com/cart", ref.link.target, "the full stop of the sentence is not part of it")
        self.assertIsNone(Trail(toast).follow(ref.link), "there is no toast after it: the frame opens it")

    def test_a_link_tag_in_the_text_is_its_name_or_the_words_after_it(self):
        toast = self.doc("See {@link Order} and {@link Money the sum} or {@link Nothing}.")
        self.assertIn("See Order and the sum or Nothing.", toast.body)
        self.assertEqual(["Order", "the sum"], words(toast), "Nothing is not declared: it is text")
        self.assertEqual(["Order", "Money"], [ref.link.label for ref in toast.refs])

    def test_the_types_of_a_type_expression_lead_on_each(self):
        toast = self.doc("@param array<string, Line> $lines the lines\n@return Money|null")
        self.assertEqual(["Line", "Money"], words(toast))
        self.assertIn("@param array<string, Line> $lines the lines\n@return Money|null", toast.body)

    def test_see_and_the_like_name_a_type_or_a_member_and_carry_on_in_text(self):
        toast = self.doc("@see Order::total() for the total\n@uses Money\n@covers Line")
        self.assertEqual(["Order::total", "Money", "Line"], words(toast))
        self.assertIn("@see Order::total() for the total\n@uses Money\n@covers Line", toast.body)

    def test_the_short_toast_leads_on_from_its_sentence(self):
        toast = self.doc("Holds {@link Money} in a {@link Line}.\n\n@see Order")
        short = self.docs.short("f", [Symbol("f", "function", self.write("f.php", "<?php\n/**\n * Holds {@link Money} in a "
                                                                          "{@link Line}.\n */\nfunction f() {}\n"), 5, 1)])
        self.assertEqual("Holds Money in a Line.", short.body)
        self.assertEqual(["Money", "Line"], words(short))
        self.assertIn("Holds Money in a Line.", toast.body)


class LanguageTests(DocumentationCase):
    def test_a_toast_has_the_language_of_the_file_of_its_declaration(self):
        self.assertEqual("php", self.docs.short("total", [self.total]).language)
        self.assertEqual("php", self.docs.whole("total", [self.total]).language)
        self.assertEqual("python", self.docs.short("ship", [self.ship]).language)
        self.assertEqual("python", self.docs.whole("ship", [self.ship]).language)

    def test_several_declarations_of_one_language_have_it_and_those_of_two_have_none(self):
        self.assertEqual("php", self.docs.short("total", [self.total, self.count]).language)
        self.assertEqual("php", self.docs.whole("total", [self.total, self.count]).language)
        self.assertEqual("", self.docs.short("x", [self.total, self.ship]).language)
        self.assertEqual("", self.docs.whole("x", [self.total, self.ship]).language)

    def test_plain_text_has_none(self):
        notes = Symbol("notes", "function", self.write("notes.txt", "x\n"), 1, 1)
        self.assertEqual("", self.docs.short("notes", [notes]).language)


class EntryTests(unittest.TestCase):
    def test_a_file_that_changed_is_read_again(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "a.php")
        with open(path, "w") as handle:
            handle.write("<?php\n/** First. */\nfunction a() {}\n")
        symbol = Symbol("a", "function", path, 3, 1)
        self.assertEqual("First.", htmldoc.entry_of(symbol).doc.summary)
        with open(path, "w") as handle:
            handle.write("<?php\n/** Second one. */\nfunction a() {}\n")
        self.assertEqual("Second one.", htmldoc.entry_of(symbol).doc.summary)

    def test_a_line_that_is_not_in_the_file_is_the_name_of_the_symbol(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "b.php")
        with open(path, "w") as handle:
            handle.write("<?php\n")
        entry = htmldoc.entry_of(Symbol("Shop\\B", "class", path, 99, 1))
        self.assertEqual(("Shop\\B", None), (entry.signature, entry.doc))

    def test_only_a_few_files_are_kept(self):
        folder = tempfile.mkdtemp()
        for number in range(htmldoc._Sources.LIMIT + 4):
            path = os.path.join(folder, f"f{number}.php")
            with open(path, "w") as handle:
                handle.write(f"<?php\n/** Number {number}. */\nfunction f{number}() {{}}\n")
            self.assertEqual(f"Number {number}.", htmldoc.entry_of(Symbol(f"f{number}", "function", path, 3, 1)).doc.summary)
        self.assertLessEqual(len(htmldoc._SOURCES._files), htmldoc._Sources.LIMIT)


if __name__ == "__main__":
    unittest.main()
