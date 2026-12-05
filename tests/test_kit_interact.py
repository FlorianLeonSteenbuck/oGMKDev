import unittest

from ogmkdev.kit.interact import (Action, Copy, Do, Field, Go, Link, Place, Pointer, Spanning, Surface, Toast, Touch,
                                  Trail, can, pointer, toast, verbs_of)


class Diagnostic(Spanning):
    """An error in the text. It says what it is when the pointer rests on it."""

    def __init__(self, message, line, start, end, level="error", priority=0):
        self.path, self.line, self.start, self.end = "a.php", line, start, end
        self.message, self.level, self.priority = message, level, priority

    def hover(self, pointer_):
        return Toast(self.level, self.level.capitalize(), self.message, priority=self.priority)


class Symbol(Spanning):
    """A name the index knows: hover shows a short doc, dwell the full one, Ctrl+click goes to the definition."""

    def __init__(self, name, line, start, end, target):
        self.path, self.line, self.start, self.end = "a.php", line, start, end
        self.name, self.target = name, target

    def hover(self, pointer_):
        return Toast("doc", self.name, "short doc")

    def dwell(self, pointer_):
        return Toast("doc", self.name, "full documentation", links=(Link("See also", to=Toast("doc", "Other", "more")),))

    def ctrl_click(self, pointer_):
        return Go(*self.target)

    def ctrl_alt_click(self, pointer_):
        return Copy(self.name)

    def middle_click(self, pointer_):
        return Do(lambda: None, "open in a split")

    def context_menu(self):
        return [("Find usages", "find-usages")]


def place(line=3, column=5, **more):
    return Place("a.php", line, column, **more)


class VerbsTests(unittest.TestCase):
    def test_a_type_says_what_it_can_do_by_its_methods(self):
        self.assertEqual(frozenset({"hover", "covers"}), verbs_of(Diagnostic("m", 1, 1, 2)))
        self.assertEqual(frozenset({"hover", "dwell", "ctrl_click", "ctrl_alt_click", "middle_click", "context_menu", "covers"}),
                         verbs_of(Symbol("s", 1, 1, 2, ("a", 1, 1))))

    def test_what_is_added_to_a_type_later_is_found(self):
        diag = Diagnostic("m", 1, 1, 2)
        Diagnostic.dwell = lambda self, pointer_: Toast("doc", "later")
        try:
            self.assertTrue(can(diag, "dwell"))
        finally:
            del Diagnostic.dwell
        self.assertFalse(can(diag, "dwell"))

    def test_private_names_and_attributes_that_are_not_methods_are_no_verbs(self):
        class Odd:
            click = "not callable"
            _hover = lambda self, p: None

        self.assertEqual(frozenset(), verbs_of(Odd()))


class PointerTests(unittest.TestCase):
    def test_the_gesture_names_its_verb(self):
        p = place()
        self.assertEqual("click", pointer(p).verb())
        self.assertEqual("ctrl_click", pointer(p, "ctrl").verb())
        self.assertEqual("ctrl_alt_click", pointer(p, "alt", "ctrl").verb())  # in the fixed order
        self.assertEqual("shift_click", pointer(p, "shift").verb())
        self.assertEqual("middle_click", pointer(p, button=2).verb())
        self.assertEqual("right_click", pointer(p, button=3).verb())
        self.assertEqual("double_click", pointer(p, presses=2).verb())
        self.assertEqual("ctrl_double_click", pointer(p, "ctrl", presses=2).verb())
        self.assertEqual("ctrl_middle_click", pointer(p, "ctrl", button=2).verb())


class SpanningTests(unittest.TestCase):
    def test_a_stretch_covers_its_columns_on_its_line(self):
        diag = Diagnostic("m", 3, 5, 9)
        self.assertTrue(diag.covers(place(3, 5)))
        self.assertTrue(diag.covers(place(3, 8)))
        self.assertFalse(diag.covers(place(3, 9)))   # the end is not included
        self.assertFalse(diag.covers(place(3, 4)))
        self.assertFalse(diag.covers(place(4, 6)))
        self.assertFalse(diag.covers(Place("b.php", 3, 6)))

    def test_an_end_of_zero_is_the_rest_of_the_line(self):
        diag = Diagnostic("m", 3, 5, 0)
        self.assertTrue(diag.covers(place(3, 500)))


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.diagnostics = [Diagnostic("Undefined variable", 3, 5, 9),
                            Diagnostic("Style: long line", 3, 1, 0, "hint")]
        self.symbols = [Symbol("render", 3, 7, 13, ("view.php", 10, 1))]
        self.surface = Surface()
        self.surface.provide("diagnostics", lambda p: [d for d in self.diagnostics if d.covers(p)])
        self.surface.provide("symbols", lambda p: [s for s in self.symbols if s.covers(p)])

    def test_the_things_at_a_place_come_from_the_providers(self):
        names = [type(thing).__name__ for thing in self.surface.things(place(3, 8))]
        self.assertEqual(["Diagnostic", "Diagnostic", "Symbol"], names)
        self.assertEqual(1, len(self.surface.things(place(3, 2))))
        self.assertEqual([], self.surface.things(place(9, 1)))

    def test_the_answer_is_always_the_current_state_of_the_model(self):
        self.assertEqual(3, len(self.surface.things(place(3, 8))))
        self.diagnostics.clear()
        self.assertEqual(1, len(self.surface.things(place(3, 8))))

    def test_a_provider_can_be_replaced_and_withdrawn(self):
        self.surface.provide("symbols", lambda p: [])
        self.assertEqual(2, len(self.surface.things(place(3, 8))))
        self.assertTrue(self.surface.withdraw("symbols"))
        self.assertFalse(self.surface.withdraw("symbols"))
        self.assertEqual(["diagnostics"], self.surface.names())

    def test_a_provider_that_fails_gives_nothing_and_the_others_still_answer(self):
        def broken(_place):
            raise RuntimeError("boom")

        self.surface.provide("broken", broken)
        self.assertEqual(3, len(self.surface.things(place(3, 8))))

    def test_the_thing_with_the_higher_priority_comes_first(self):
        self.diagnostics.append(Diagnostic("urgent", 3, 1, 0, "hint", priority=5))
        self.assertEqual("urgent", self.surface.things(place(3, 8))[0].message)


class TouchTests(unittest.TestCase):
    def setUp(self):
        self.error = Diagnostic("Undefined variable", 3, 5, 9, "error")
        self.hint = Diagnostic("Style", 3, 1, 0, "hint")
        self.symbol = Symbol("render", 3, 7, 13, ("view.php", 10, 1))
        self.touch = Touch(place(3, 8), [self.hint, self.symbol, self.error])

    def test_hover_gives_the_toasts_the_more_serious_first(self):
        toasts = self.touch.hover()
        self.assertEqual(["error", "hint", "doc"], [t.kind for t in toasts])

    def test_dwell_gives_the_bigger_answer_of_the_things_that_have_one(self):
        toasts = self.touch.dwell()
        self.assertEqual(1, len(toasts))
        self.assertEqual("full documentation", toasts[0].body)

    def test_a_ctrl_click_goes_to_the_definition(self):
        self.assertEqual(Go("view.php", 10, 1), self.touch.click(pointer(place(3, 8), "ctrl")))

    def test_the_other_special_clicks_reach_their_own_methods(self):
        self.assertEqual(Copy("render"), self.touch.click(pointer(place(3, 8), "ctrl", "alt")))
        self.assertIsInstance(self.touch.click(pointer(place(3, 8), button=2)), Do)

    def test_a_gesture_nothing_answers_gives_none(self):
        self.assertIsNone(self.touch.click(pointer(place(3, 8))))            # a plain click: no thing has click
        self.assertIsNone(self.touch.click(pointer(place(3, 8), "shift")))
        self.assertIsNone(Touch(place(), []).click(pointer(place(), "ctrl")))

    def test_the_first_thing_that_reacts_wins_and_one_that_declines_is_passed(self):
        class Declines(Spanning):
            line, start, end = 3, 1, 20

            def ctrl_click(self, pointer_):
                return False

        class Takes(Spanning):
            line, start, end = 3, 1, 20

            def ctrl_click(self, pointer_):
                return Go("taken.php")

        touch = Touch(place(3, 8), [Declines(), Takes(), self.symbol])
        self.assertEqual(Go("taken.php"), touch.click(pointer(place(3, 8), "ctrl")))

    def test_a_thing_that_fails_does_not_break_the_others(self):
        class Fails(Spanning):
            def hover(self, pointer_):
                raise RuntimeError("boom")

        touch = Touch(place(), [Fails(), self.error])
        self.assertEqual(["error"], [t.kind for t in touch.hover()])

    def test_the_verbs_at_a_place_are_those_of_all_the_things(self):
        verbs = self.touch.verbs()
        self.assertTrue({"hover", "dwell", "ctrl_click", "middle_click"} <= verbs)

    def test_clickable_things_are_underlined(self):
        # only what can be clicked and says where it sits: the symbol, not the diagnostics
        self.assertEqual([(3, 7, 13)], self.touch.marks())
        self.assertTrue(self.touch.clickable())
        self.assertFalse(Touch(place(), [self.error]).clickable())
        self.assertEqual([], Touch(place(), [self.error]).marks())

    def test_the_mouse_cursor_follows_what_can_be_done(self):
        self.assertEqual("pointer", self.touch.cursor())
        self.assertEqual("text", Touch(place(), [self.error]).cursor())

        class Helpful(Spanning):
            def cursor(self, pointer_):
                return "help"

        self.assertEqual("help", Touch(place(), [Helpful()]).cursor())

    def test_the_context_menu_entries_come_from_the_things_that_have_them(self):
        self.assertEqual([self.symbol], self.touch.menu())


class ToastTests(unittest.TestCase):
    def test_a_toast_has_a_kind_and_a_severity(self):
        self.assertEqual(3, toast("error", "x").severity)
        self.assertEqual(2, toast("warning").severity)
        self.assertEqual(1, toast("hint").severity)
        self.assertEqual(0, toast("doc").severity)
        with self.assertRaises(ValueError):
            toast("loud")

    def test_a_template_toast_is_a_big_box_with_its_fields(self):
        box = toast("template", "foreach", "foreach ($items as $item) {\n    $0\n}", big=True,
                    fields=(Field("items", "$items", 9, 15), Field("item", "$item", 19, 24)))
        self.assertTrue(box.big)
        self.assertEqual(["items", "item"], [f.name for f in box.fields])

    def test_a_toast_can_ask_the_editor_to_highlight_a_range_and_offer_actions(self):
        box = toast("doc", "render", mark=(3, 7, 3, 13), actions=(Action("Open", lambda: "opened"),))
        self.assertEqual((3, 7, 3, 13), box.mark)
        self.assertEqual("opened", box.actions[0].run())


class TrailTests(unittest.TestCase):
    def setUp(self):
        self.leaf = Toast("doc", "Leaf", "the end")
        self.middle = Toast("doc", "Middle", "text", links=(Link("Leaf", to=self.leaf),))
        self.first = Toast("doc", "First", "text", links=(Link("Middle", to=self.middle), Link("Away", target="a.php:3"),
                                                         Link("Dead")))
        self.trail = Trail(self.first)

    def test_following_a_link_shows_the_next_toast_and_back_returns(self):
        self.assertIs(self.middle, self.trail.follow(self.first.links[0]))
        self.assertIs(self.middle, self.trail.current)
        self.assertIs(self.leaf, self.trail.follow(self.middle.links[0]))
        self.assertEqual(["First", "Middle", "Leaf"], [t.title for t in self.trail.history()])
        self.assertIs(self.middle, self.trail.back())
        self.assertIs(self.first, self.trail.back())
        self.assertIsNone(self.trail.back())
        self.assertTrue(self.trail.can_forward)
        self.assertIs(self.middle, self.trail.forward())

    def test_following_a_new_link_drops_what_was_ahead(self):
        self.trail.follow(self.first.links[0])
        self.trail.back()
        other = Toast("doc", "Other")
        self.trail.follow(Link("Other", to=other))
        self.assertEqual(["First", "Other"], [t.title for t in self.trail.history()])
        self.assertFalse(self.trail.can_forward)

    def test_a_link_without_a_next_toast_changes_nothing(self):
        self.assertIsNone(self.trail.follow(self.first.links[1]))   # a target to leave for
        self.assertIsNone(self.trail.follow(self.first.links[2]))   # nothing at all
        self.assertIs(self.first, self.trail.current)

    def test_a_link_can_lead_to_a_thing_or_to_a_function(self):
        symbol = Symbol("render", 3, 7, 13, ("v.php", 1, 1))
        self.assertEqual("full documentation", self.trail.follow(Link("render", to=symbol)).body)
        self.assertEqual("lazy", self.trail.follow(Link("lazy", to=lambda: Toast("doc", "lazy"))).title)
        self.assertIsNone(self.trail.follow(Link("broken", to=lambda: 1 / 0)))


if __name__ == "__main__":
    unittest.main()
