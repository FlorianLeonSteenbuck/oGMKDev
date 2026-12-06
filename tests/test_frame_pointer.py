"""The things the mouse touches in an editor, and the answer of the frame to the mouse, without a window: the rows the Howl editors
queue (``pointer_event``), the types of the things (``Definition``, ``FileLink``), the providers that find them at a place and
``Pointers``, which asks the surface what is under the mouse and carries out what the things answer.

The same, with a real pointer in a frame, is in test_ui_frame_pointer.py.
"""

import os
import tempfile
import unittest

from ogmkdev.frame.howl import PointerEvent, pointer_event
from ogmkdev.frame.pointer import Pointers
from ogmkdev.frame.things import Definition, FileLink, definitions_at, file_links_at
from ogmkdev.index import Symbol
from ogmkdev.kit.interact import Copy, Do, Go, Place, Surface, Toast, can, pointer


class Host:
    """What the frame does, written down: it is the host of the mouse and the navigator of the things."""

    def __init__(self):
        self.said, self.opened, self.beside, self.copied, self.listed, self.usages, self.unfollowed = [], [], [], [], [], [], []
        self.toasts, self.hidden = [], []  # what was shown (place, toasts), and each time they were taken away (with grace or not)
        self.on_toast = False              # the mouse is on a toast

    def open_place(self, path, line=0, column=0):
        self.opened.append((path, line, column))

    def open_beside(self, path, line=0, column=0):
        self.beside.append((path, line, column))

    def show_definitions(self, word, symbols):
        self.listed.append((word, list(symbols)))

    def find_usages_of(self, name):
        self.usages.append(name)

    def copy_text(self, text):
        self.copied.append(text)

    def set_status(self, text):
        self.said.append(text)

    def nothing_to_follow(self, pointer_):
        self.unfollowed.append(pointer_)

    def show_toasts(self, place, toasts):
        self.toasts.append((place, list(toasts)))

    def hide_toasts(self, grace=False):
        self.hidden.append(grace)

    def toast_has_pointer(self):
        return self.on_toast


class FakeEditors:
    """The Howl editors as the frame sees them: events queued by the mouse, and the marks the frame gave back."""

    def __init__(self, events=()):
        self.queue = list(events)
        self.marks = []
        self.asked = []  # the files each take_pointer asked for

    def take_pointer(self, paths=None):
        self.asked.append(paths)
        taken, self.queue = self.queue, []
        return taken

    def pointer_marks(self, path, marks, cursor="", verbs=()):
        self.marks.append((path, list(marks), cursor, sorted(verbs)))
        return True


class FakeIndex:
    def __init__(self, *symbols):
        self.symbols = symbols

    def definitions(self, name):
        return [symbol for symbol in self.symbols if symbol.name.rsplit("\\", 1)[-1].lower() == name.lower()]


def symbol(name="Shop\\Cart", kind="class", file="/p/src/Cart.php", line=5, column=7):
    return Symbol(name, kind, file, line, column)


def place(**more):
    fields = dict(path="/p/use.php", line=5, column=14, word="Cart", word_start=13, word_end=17, text="$cart = new Cart();")
    fields.update(more)
    return Place(**fields)


# ------------------------------------------------------------------------------------------------------------ the rows


class PointerEventTests(unittest.TestCase):
    HOVER = "hover\t/p/use.php\t5\t14\t13\t17\t107\t80\t0\t0\t\tCart\t$cart = new Cart();"

    def test_a_hover_row_has_the_place_with_the_word_and_its_stretch(self):
        event = pointer_event(self.HOVER)
        self.assertEqual("hover", event.kind)
        self.assertEqual(Place(path="/p/use.php", line=5, column=14, x=107, y=80, word="Cart", word_start=13, word_end=17,
                               text="$cart = new Cart();"), event.place)
        self.assertEqual(frozenset(), event.modifiers)

    def test_a_click_row_has_the_button_the_presses_and_the_keys_that_were_held(self):
        event = pointer_event("click\t/p/use.php\t5\t14\t13\t17\t107\t80\t2\t1\tctrl,shift\tCart\t$cart = new Cart();")
        self.assertEqual(("click", 2, 1, frozenset({"ctrl", "shift"})), (event.kind, event.button, event.presses, event.modifiers))
        self.assertEqual("ctrl_shift_middle_click", event.pointer.verb())

    def test_the_pointer_of_a_ctrl_click_is_a_ctrl_click(self):
        event = pointer_event("click\t/p/use.php\t5\t14\t13\t17\t0\t0\t1\t1\tctrl\tCart\t")
        self.assertEqual("ctrl_click", event.pointer.verb())
        self.assertEqual(event.place, event.pointer.place)

    def test_a_row_without_the_button_is_a_plain_click(self):
        event = pointer_event("click\t/p/use.php\t5\t14\t0\t0\t0\t0\t0\t0\t\t\t")
        self.assertEqual("click", event.pointer.verb())

    def test_a_row_may_have_no_word_and_no_text(self):
        event = pointer_event("hover\t/p/use.php\t5\t3\t0\t0\t10\t80\t0\t0\t\t\t")
        self.assertEqual(("", 0, 0, ""), (event.place.word, event.place.word_start, event.place.word_end, event.place.text))

    def test_leave_has_the_path_only(self):
        event = pointer_event("leave\t/p/use.php")
        self.assertEqual(("leave", "/p/use.php"), (event.kind, event.place.path))

    def test_what_is_no_row_of_the_mouse_is_none(self):
        for row in ("", "scroll\t/p/use.php", "hover\t/p/use.php\t5", "hover\t/p/use.php\tx\t14\t13\t17\t1\t1\t0\t0\t\tCart\t"):
            self.assertIsNone(pointer_event(row), repr(row))


# ----------------------------------------------------------------------------------------------------- the things


class DefinitionTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()

    def definition(self, *symbols):
        return Definition("/p/use.php", 5, 13, 17, "Cart", symbols or [symbol()], self.host)

    def test_it_says_what_it_can_do_by_its_methods(self):
        thing = self.definition()
        for verb in ("ctrl_click", "middle_click", "context_menu", "covers", "hover", "dwell"):
            self.assertTrue(can(thing, verb), verb)
        for verb in ("click", "alt_click", "ctrl_alt_click", "double_click"):
            self.assertFalse(can(thing, verb), verb)

    def test_without_documentation_it_has_no_toast(self):
        thing = self.definition()
        self.assertIsNone(thing.hover(pointer(place())))
        self.assertIsNone(thing.dwell(pointer(place())))

    def test_ctrl_click_goes_to_the_only_declaration(self):
        reaction = self.definition(symbol(column=0)).ctrl_click(pointer(place(), "ctrl"))
        self.assertEqual(Go("/p/src/Cart.php", 5, 1), reaction, "a column of 0 is the start of the line")
        self.assertEqual(Go("/p/src/Cart.php", 5, 7), self.definition().ctrl_click(pointer(place(), "ctrl")))

    def test_ctrl_click_lists_the_declarations_when_there_are_several(self):
        first, second = symbol(file="/p/a.php"), symbol(file="/p/b.php")
        reaction = self.definition(first, second).ctrl_click(pointer(place(), "ctrl"))
        self.assertIsInstance(reaction, Do)
        reaction.run()
        self.assertEqual([("Cart", [first, second])], self.host.listed)

    def test_a_middle_click_opens_the_only_declaration_beside(self):
        reaction = self.definition().middle_click(pointer(place(), button=2))
        self.assertIsInstance(reaction, Do)
        reaction.run()
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.beside)

    def test_a_middle_click_on_several_declarations_asks_for_the_choice_as_ctrl_click_does(self):
        first, second = symbol(file="/p/a.php"), symbol(file="/p/b.php")
        self.definition(first, second).middle_click(pointer(place(), button=2)).run()
        self.assertEqual([("Cart", [first, second])], self.host.listed)
        self.assertEqual([], self.host.beside)

    def test_the_context_menu_has_the_definition_the_side_and_the_usages(self):
        entries = self.definition().context_menu()
        self.assertEqual(["Go to Definition of Cart", "Open Definition of Cart Beside", "Find Usages of Cart"],
                         [label for label, _action, _target in entries])
        self.assertEqual(3, len({action for _label, action, _target in entries}), "each has an action of its own")
        for _label, _action, target in entries:
            target()
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.opened)
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.beside)
        self.assertEqual(["Cart"], self.host.usages)

    def test_the_context_menu_lists_the_declarations_when_there_are_several(self):
        first, second = symbol(file="/p/a.php"), symbol(file="/p/b.php")
        self.definition(first, second).context_menu()[0][2]()
        self.assertEqual([("Cart", [first, second])], self.host.listed)
        self.assertEqual([], self.host.opened)


class FileLinkTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.here = os.path.join(self._directory.name, "style.css")
        with open(self.here, "w", encoding="utf-8") as handle:
            handle.write("body {}\n")

    def link(self, target=None):
        return FileLink("/p/page.php", 4, 30, 42, target or self.here, "/style.css", self.host)

    def test_a_link_to_a_file_that_is_there_is_underlined_and_opens_with_ctrl_click(self):
        link = self.link()
        self.assertTrue(link.underline)
        self.assertEqual(Go(self.here), link.ctrl_click(pointer(place(), "ctrl")))

    def test_a_middle_click_opens_it_beside(self):
        reaction = self.link().middle_click(pointer(place(), button=2))
        reaction.run()
        self.assertEqual([(self.here, 0, 0)], self.host.beside)

    def test_the_context_menu_opens_it_beside_and_copies_its_path(self):
        entries = self.link().context_menu()
        self.assertEqual(["Open style.css Beside", "Copy Path"], [label for label, _action, _target in entries])
        for _label, _action, target in entries:
            target()
        self.assertEqual([(self.here, 0, 0)], self.host.beside)
        self.assertEqual([self.here], self.host.copied)

    def test_a_link_to_a_file_that_is_not_there_is_not_underlined_and_the_click_says_so(self):
        link = self.link(self.here + ".gone")
        self.assertFalse(link.underline)
        for reaction in (link.ctrl_click(pointer(place(), "ctrl")), link.middle_click(pointer(place(), button=2))):
            self.assertIsInstance(reaction, Toast)
            self.assertEqual("warning", reaction.kind)
            self.assertIn("is not a file", reaction.body)
        self.assertEqual([], link.context_menu())

    def test_the_surface_underlines_what_is_there_and_not_what_is_missing(self):
        surface = Surface()
        surface.provide("links", lambda _place: [self.link(), self.link(self.here + ".gone")])
        self.assertEqual([(4, 30, 42)], surface.touch(place(line=4, column=31)).marks())
        surface.provide("links", lambda _place: [self.link(self.here + ".gone")])
        touch = surface.touch(place(line=4, column=31))
        self.assertEqual([], touch.marks())
        self.assertIsInstance(touch.click(pointer(place(), "ctrl")), Toast, "a click on it is still answered")


# -------------------------------------------------------------------------------------------------------- providers


class DefinitionsAtTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()
        self.asked = []

    def provider(self, index, enabled=True):
        def markup_enabled(path):
            self.asked.append(path)
            return enabled

        return definitions_at(lambda: index, markup_enabled, self.host)

    def test_a_word_the_index_declares_is_a_definition_at_the_stretch_of_the_word(self):
        found = self.provider(FakeIndex(symbol()))(place())
        self.assertEqual(1, len(found))
        thing = found[0]
        self.assertEqual(("/p/use.php", 5, 13, 17, "Cart"), (thing.path, thing.line, thing.start, thing.end, thing.word))
        self.assertEqual([symbol()], thing.symbols)

    def test_nothing_is_there_without_a_word_without_an_index_or_for_a_word_it_does_not_know(self):
        self.assertEqual([], self.provider(FakeIndex(symbol()))(place(word="", word_start=0, word_end=0)))
        self.assertEqual([], self.provider(None)(place()))
        self.assertEqual([], self.provider(FakeIndex(symbol()))(place(word="Order")))

    def test_a_click_that_comes_with_a_word_but_no_stretch_is_answered_too(self):
        found = self.provider(FakeIndex(symbol()))(place(word_start=0, word_end=0))
        self.assertEqual(1, len(found), "a Ctrl+click that a command asks for names the word only")
        self.assertEqual([], Surfaceless.marks(found), "there is nothing to underline")

    def test_the_ids_and_declarations_of_markup_are_definitions_only_where_markup_applies(self):
        ids = symbol("box", kind="id", file="/p/index.html", line=9)
        both = FakeIndex(symbol("Shop\\box", kind="class"), ids)
        self.assertEqual(2, len(self.provider(both, True)(place(word="box"))[0].symbols))
        self.assertEqual(1, len(self.provider(both, False)(place(word="box"))[0].symbols))
        self.assertEqual([], self.provider(FakeIndex(ids), False)(place(word="box")))

    def test_the_settings_are_not_asked_for_a_word_that_has_no_id_or_declaration(self):
        self.provider(FakeIndex(symbol()))(place())
        self.assertEqual([], self.asked, "reading the settings of a file for every word the mouse passes would be slow")


class Surfaceless:
    @staticmethod
    def marks(things):
        surface = Surface()
        surface.provide("things", lambda _place: things)
        return surface.touch(place()).marks()


class FileLinksAtTests(unittest.TestCase):
    PHP = '<?php echo file_get_contents(__DIR__ . "/style.css"); ?>'
    HTML = '<link rel="stylesheet" href="css/style.css?v=2#top">'

    def setUp(self):
        self.host = Host()

    def provider(self, enabled=True):
        return file_links_at(lambda path: enabled, self.host)

    def test_a_path_built_from_dir_is_a_link_at_the_stretch_of_its_literals(self):
        column = self.PHP.index('"/style.css"') + 3
        found = self.provider()(place(path="/p/site/page.php", line=2, column=column, text=self.PHP, word="style"))
        self.assertEqual(1, len(found))
        link = found[0]
        start = self.PHP.index('"/style.css"') + 1
        self.assertEqual(("/p/site/style.css", 2, start, start + len('"/style.css"')), (link.target, link.line, link.start, link.end))

    def test_the_rest_of_the_php_line_is_no_link(self):
        self.assertEqual([], self.provider()(place(path="/p/site/page.php", column=3, text=self.PHP)))

    def test_the_value_of_a_reference_in_a_markup_file_is_a_link_next_to_the_file(self):
        column = self.HTML.index("style.css") + 2
        found = self.provider()(place(path="/p/site/index.html", column=column, text=self.HTML, word="style"))
        self.assertEqual(1, len(found))
        link = found[0]
        start = self.HTML.index("css/style.css") + 1
        self.assertEqual(("/p/site/css/style.css", start, start + len("css/style.css?v=2#top")), (link.target, link.start, link.end),
                         "the stretch is the value as written, the target is the file without query and fragment")
        self.assertEqual("css/style.css?v=2#top", link.shown)

    def test_references_that_are_no_files_are_no_links(self):
        for value in ("#box", "https://example.org/a.css", "mailto:me@example.org", "?only=query"):
            text = f'<a href="{value}">x</a>'
            self.assertEqual([], self.provider()(place(path="/p/site/index.html", column=text.index(value) + 2, text=text)), value)

    def test_references_are_links_only_where_markup_applies(self):
        column = self.HTML.index("style.css") + 2
        self.assertEqual([], self.provider(False)(place(path="/p/site/index.html", column=column, text=self.HTML)))
        self.assertEqual([], self.provider(True)(place(path="/p/site/index.html", column=3, text=self.HTML)))

    def test_without_text_or_file_there_is_nothing(self):
        self.assertEqual([], self.provider()(place(text="")))
        self.assertEqual([], self.provider()(place(path="", text=self.HTML, column=20)))


# --------------------------------------------------------------------------------------------------------- Pointers


class Speaker:
    """A thing that has a short toast and a whole one, and counts how often it was asked for them."""

    def __init__(self, hover=None, dwell=None):
        self._hover, self._dwell = hover, dwell
        self.asked = []

    def hover(self, pointer_):
        self.asked.append("hover")
        return self._hover

    def dwell(self, pointer_):
        self.asked.append("dwell")
        return self._dwell


class RestingTests(unittest.TestCase):
    """The toasts of a word that the mouse rests on: the short one after a moment, the whole one when it stays, and gone when the
    mouse moves on, leaves the text or clicks."""

    def setUp(self):
        self.now = 100.0
        self.host = Host()
        self.surface = Surface()
        self.editors = FakeEditors()
        self.wanted = True
        self.speaker = Speaker(Toast("doc", "short"), Toast("doc", "whole", "all of it"))
        self.surface.provide("speaker", lambda where: [self.speaker] if where.word else [])
        self.pointers = Pointers(self.editors, self.surface, self.host, clock=lambda: self.now, hover_delay=0.5,
                                 dwell_delay=1.5, toasts_wanted=lambda: self.wanted)

    def hover(self, **more):
        self.pointers.handle(PointerEvent("hover", place(**more)))

    def wait(self, seconds):
        self.now += seconds
        self.pointers.tick()

    def shown(self):
        return [[toast.title for toast in toasts] for _place, toasts in self.host.toasts]

    def test_nothing_shows_before_the_mouse_has_rested_a_moment(self):
        self.hover()
        self.wait(0.4)
        self.assertEqual([], self.host.toasts)

    def test_the_short_toast_shows_when_the_mouse_has_rested_and_once(self):
        self.hover()
        self.wait(0.5)
        self.assertEqual([["short"]], self.shown())
        self.wait(0.3)
        self.wait(0.3)
        self.assertEqual([["short"]], self.shown(), "not again while it stays")
        self.assertEqual(["hover"], self.speaker.asked)

    def test_the_toasts_are_for_the_place_the_mouse_rests_at(self):
        self.hover(column=15)
        self.wait(0.6)
        self.assertEqual(15, self.host.toasts[0][0].column)
        self.assertEqual("Cart", self.host.toasts[0][0].word)

    def test_the_whole_toast_shows_when_the_mouse_stays_and_takes_the_place_of_the_short_one(self):
        self.hover()
        self.wait(0.6)
        self.wait(0.6)
        self.assertEqual([["short"]], self.shown())
        self.wait(0.5)
        self.assertEqual([["short"], ["whole"]], self.shown())
        self.wait(5)
        self.assertEqual([["short"], ["whole"]], self.shown(), "and that is all")
        self.assertEqual(["hover", "dwell"], self.speaker.asked)

    def test_a_long_wait_between_two_ticks_gives_both_in_order(self):
        self.hover()
        self.wait(3)
        self.assertEqual([["short"], ["whole"]], self.shown())

    def test_a_word_that_has_no_short_toast_gets_the_whole_one_alone(self):
        self.speaker._hover = None
        self.hover()
        self.wait(0.6)
        self.assertEqual([], self.host.toasts)
        self.wait(1.0)
        self.assertEqual([["whole"]], self.shown())

    def test_a_word_that_has_no_whole_toast_keeps_the_short_one(self):
        self.speaker._dwell = None
        self.hover()
        self.wait(3)
        self.assertEqual([["short"]], self.shown())
        self.assertEqual([], self.host.hidden, "the short one is not taken away for it")

    def test_another_word_takes_the_toasts_away_with_a_grace_and_starts_the_time_again(self):
        self.hover()
        self.wait(0.6)
        self.hover(column=3, word="$cart", word_start=1, word_end=6)
        self.assertEqual([True], self.host.hidden, "on its way down into the toast the mouse crosses the words below")
        self.wait(0.4)
        self.assertEqual([["short"]], self.shown(), "the new word has rested for 0.4 seconds only")
        self.wait(0.2)
        self.assertEqual([["short"], ["short"]], self.shown())

    def test_the_text_under_a_toast_does_not_answer_for_the_mouse_that_is_on_the_toast(self):
        """When a toast changes under the mouse (a click on a link of it) the editor beneath says that the mouse came to a word:
        the toast of that word would take the place of the one that the mouse is reading."""
        self.hover()
        self.wait(0.6)
        self.assertEqual([["short"]], self.shown())
        self.pointers.handle(PointerEvent("leave", Place(path="/p/use.php")))  # the mouse went into the toast
        self.host.on_toast = True
        self.hover(column=3, word="$cart", word_start=1, word_end=6)  # what the editor says of the text under it
        self.wait(3)
        self.assertEqual([["short"]], self.shown(), "no toast for a word that is under a toast")
        self.assertEqual([True], self.host.hidden, "nothing else was taken away")
        self.assertIsNone(self.pointers.touch)
        self.host.on_toast = False
        self.hover(column=3, word="$cart", word_start=1, word_end=6)  # the mouse is on the text: the word counts
        self.wait(0.6)
        self.assertEqual([["short"], ["short"]], self.shown())

    def test_the_same_word_keeps_its_toasts_while_the_mouse_moves_over_it(self):
        self.hover(column=13)
        self.wait(0.6)
        self.hover(column=14)
        self.hover(column=16)
        self.assertEqual([], self.host.hidden)
        self.wait(1.0)
        self.assertEqual([["short"], ["whole"]], self.shown(), "the time of the word is counted from where it came to it")

    def test_a_place_without_a_word_is_the_same_while_the_mouse_stays_on_the_character(self):
        self.speaker = Speaker(Toast("hint", "a hint"))
        self.surface.provide("speaker", lambda where: [self.speaker])
        self.hover(word="", word_start=0, word_end=0, column=4)
        self.hover(word="", word_start=0, word_end=0, column=4)
        self.wait(0.6)
        self.assertEqual([["a hint"]], self.shown())
        self.hover(word="", word_start=0, word_end=0, column=5)
        self.assertEqual([True], self.host.hidden, "another character is another place")

    def test_leaving_the_text_takes_them_away_with_a_grace_and_the_time_stops(self):
        self.hover()
        self.wait(0.6)
        self.pointers.handle(PointerEvent("leave", Place(path="/p/use.php")))
        self.assertEqual([True], self.host.hidden, "the mouse may be on its way into a toast")
        self.wait(5)
        self.assertEqual([["short"]], self.shown())

    def test_a_click_takes_them_away_and_the_word_has_none_until_the_mouse_moves_on(self):
        self.hover()
        self.wait(0.6)
        self.pointers.handle(PointerEvent("click", place(), frozenset(), 1, 1))
        self.assertEqual([False], self.host.hidden)
        self.wait(5)
        self.assertEqual([["short"]], self.shown())
        self.hover(column=3, word="$cart", word_start=1, word_end=6)
        self.wait(0.6)
        self.assertEqual([["short"], ["short"]], self.shown())

    def test_a_click_before_the_toasts_came_keeps_them_from_coming(self):
        self.hover()
        self.wait(0.2)
        self.pointers.handle(PointerEvent("click", place(), frozenset(), 1, 1))
        self.wait(5)
        self.assertEqual([], self.host.toasts)

    def test_they_are_not_shown_while_the_user_does_not_want_them(self):
        self.wanted = False
        self.hover()
        self.wait(5)
        self.assertEqual([], self.host.toasts)
        self.assertEqual([], self.speaker.asked, "and the things are not asked for them")
        self.wanted = True
        self.wait(0.1)
        self.assertEqual([["short"], ["whole"]], self.shown(), "they come once the user wants them")

    def test_nothing_is_asked_while_the_mouse_is_off_the_text(self):
        self.wait(5)
        self.assertEqual([], self.speaker.asked)

    def test_things_that_say_nothing_are_asked_once_and_show_nothing(self):
        self.speaker._hover = self.speaker._dwell = None
        self.hover()
        self.wait(1)
        self.wait(1)
        self.wait(1)
        self.assertEqual([], self.host.toasts)
        self.assertEqual(["hover", "dwell"], self.speaker.asked)

    def test_a_host_that_shows_no_toasts_is_not_asked_to(self):
        class Plain:
            def editor_paths(self):
                return ["/p/use.php"]

        pointers = Pointers(self.editors, self.surface, Plain(), clock=lambda: self.now, hover_delay=0.5, dwell_delay=1.5)
        pointers.handle(PointerEvent("hover", place()))
        self.now += 3
        pointers.tick()
        pointers.handle(PointerEvent("click", place(), frozenset(), 1, 1))
        pointers.handle(PointerEvent("leave", Place(path="/p/use.php")))

    def test_poll_counts_the_time_too(self):
        self.editors.queue = [PointerEvent("hover", place())]
        self.pointers.poll()
        self.now += 0.6
        self.pointers.poll()
        self.assertEqual([["short"]], self.shown())

    def test_the_toasts_of_several_things_come_together_the_more_serious_first(self):
        self.surface.provide("error", lambda where: [Speaker(Toast("error", "broken"))] if where.word else [])
        self.hover()
        self.wait(0.6)
        self.assertEqual([["broken", "short"]], self.shown())


class PointersTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()
        self.surface = Surface()
        self.editors = FakeEditors()
        self.pointers = Pointers(self.editors, self.surface, self.host)
        self.surface.provide("definitions", definitions_at(lambda: FakeIndex(symbol()), lambda _path: True, self.host))

    def hover(self, **more):
        return PointerEvent("hover", place(**more))

    def click(self, *modifiers, button=1, presses=1, **more):
        return PointerEvent("click", place(**more), frozenset(modifiers), button, presses)

    def test_poll_answers_every_event_the_editors_queued(self):
        self.editors.queue = [self.hover(), self.click("ctrl")]
        self.assertEqual(2, self.pointers.poll())
        self.assertEqual(0, self.pointers.poll(), "each event comes once")
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.opened)

    def test_poll_takes_the_events_of_the_files_the_host_has_open_only(self):
        self.host.editor_paths = lambda: ["/p/use.php", "/p/src/Cart.php"]
        self.pointers.poll()
        self.assertEqual([["/p/use.php", "/p/src/Cart.php"]], self.editors.asked)

    def test_poll_takes_every_event_for_a_host_that_names_no_files(self):
        self.pointers.poll()
        self.assertEqual([None], self.editors.asked)

    def test_hover_gives_the_editor_the_marks_the_cursor_and_the_gestures_of_the_things_there(self):
        self.pointers.handle(self.hover())
        self.assertEqual([("/p/use.php", [(5, 13, 17)], "pointer", ["ctrl_click", "middle_click"])], self.editors.marks,
                         "only the gestures are told, not hover or covers")

    def test_hover_tells_the_editor_nothing_where_there_is_nothing_to_click(self):
        self.pointers.handle(self.hover(word="Order"))
        self.assertEqual([], self.editors.marks)
        self.assertEqual([], self.pointers.touch.things)

    def test_the_things_under_the_mouse_are_kept_for_the_context_menu(self):
        self.pointers.handle(self.hover())
        self.assertEqual(place(), self.pointers.place)
        self.assertEqual(1, len(self.pointers.menu()))

    def test_leave_forgets_the_things(self):
        self.pointers.handle(self.hover())
        self.pointers.handle(PointerEvent("leave", Place(path="/p/use.php")))
        self.assertIsNone(self.pointers.place)
        self.assertEqual([], self.pointers.menu())

    def test_the_menu_takes_the_events_that_wait_first(self):
        self.editors.queue = [self.hover()]
        self.assertEqual(1, len(self.pointers.menu()))

    def test_a_ctrl_click_goes_where_the_thing_says(self):
        reaction = self.pointers.handle(self.click("ctrl"))
        self.assertEqual(Go("/p/src/Cart.php", 5, 7), reaction)
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.opened)

    def test_a_middle_click_is_answered_by_the_thing_that_has_a_middle_click(self):
        self.pointers.handle(self.click(button=2))
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.beside)

    def test_a_ctrl_click_that_finds_nothing_is_the_hosts_to_answer(self):
        self.pointers.handle(self.click("ctrl", word="Order"))
        self.assertEqual(["Order"], [pointer_.place.word for pointer_ in self.host.unfollowed])

    def test_other_gestures_that_find_nothing_are_not_asked_about(self):
        self.pointers.handle(self.click(button=2, word="Order"))
        self.pointers.handle(self.click(word="Cart"))
        self.assertEqual([], self.host.unfollowed)

    def test_what_a_thing_answers_is_carried_out(self):
        ran = []

        class Thing:
            def ctrl_click(self, pointer_):
                return Copy("text")

            def middle_click(self, pointer_):
                return Do(lambda: ran.append("did"), "do it")

            def ctrl_double_click(self, pointer_):
                return Toast("warning", "Careful", "this is a warning")

            def shift_click(self, pointer_):
                return Toast("info", "", "only a body")

        self.surface.provide("things", lambda _place: [Thing()])
        self.pointers.handle(self.click("ctrl", word=""))
        self.pointers.handle(self.click(button=2, word=""))
        self.pointers.handle(self.click("ctrl", presses=2, word=""))
        self.pointers.handle(self.click("shift", word=""))
        self.assertEqual(["text"], self.host.copied)
        self.assertEqual(["did"], ran)
        self.assertEqual(["Careful: this is a warning", "only a body"], self.host.said)

    def test_a_thing_that_fails_at_its_answer_does_not_break_the_click(self):
        class Broken:
            def ctrl_click(self, pointer_):
                raise RuntimeError("no")

        self.surface.provide("broken", lambda _place: [Broken()])
        self.pointers.handle(self.click("ctrl"))
        self.assertEqual([("/p/src/Cart.php", 5, 7)], self.host.opened, "the others answer")


if __name__ == "__main__":
    unittest.main()
