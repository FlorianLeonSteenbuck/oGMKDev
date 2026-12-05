import unittest

from ogmkdev.kit.menus import SEPARATOR, Contexts, Item, Menu, MenuBar, contributions


def bar():
    menus = MenuBar()
    file = menus.menu("File")
    file.add("Open", "open", "open_dialog", "<Control>o")
    file.add("Save", "save", "save_current")
    file.separator()
    file.add("Quit", "quit", "quit_frame")
    tools = menus.menu("Tools")
    navigate = tools.group("Navigate")
    navigate.add("Go to Definition", "definition", "go_to_definition")
    navigate.add("Show Structure", "structure", "show_structure")
    return menus


class MenuTests(unittest.TestCase):
    def test_entries_come_in_the_order_they_were_added(self):
        menus = bar()
        self.assertEqual(["File", "Tools"], menus.titles())
        self.assertEqual(["open", "save", "quit"], menus.find("File").actions())
        self.assertEqual(["definition", "structure"], menus.find("Tools/Navigate").actions())

    def test_an_entry_goes_before_or_after_another(self):
        menus = bar()
        menus.extend("Tools/Navigate", "Metrics", "metrics", "show_metrics", after="definition")
        menus.extend("File", "Close", "close", "close_tab", before="quit")
        self.assertEqual(["definition", "metrics", "structure"], menus.find("Tools/Navigate").actions())
        self.assertEqual(["open", "save", "close", "quit"], menus.find("File").actions())

    def test_a_missing_menu_on_the_way_is_made(self):
        menus = bar()
        menus.extend("Tools/Extras/Deep", "Thing", "thing", "do_thing")
        self.assertEqual(["thing"], menus.find("Tools/Extras/Deep").actions())
        self.assertIsNotNone(menus.find("Tools/Extras"))

    def test_an_anchor_that_is_not_there_puts_the_entry_at_the_end(self):
        menus = bar()
        menus.extend("File", "Late", "late", after="no-such-action")
        self.assertEqual("late", menus.find("File").actions()[-1])

    def test_find_by_action_name_or_label_and_remove(self):
        menus = bar()
        self.assertEqual("Quit", menus.find("File/quit").label)
        self.assertEqual("quit", menus.find("File/Quit").action)
        self.assertIsNone(menus.find("File/nothing"))
        self.assertIsNone(menus.find("Nowhere/save"))
        self.assertTrue(menus.remove("structure"))
        self.assertFalse(menus.remove("structure"))
        self.assertEqual(["definition"], menus.find("Tools/Navigate").actions())

    def test_walk_gives_the_menu_path_of_every_item(self):
        paths = {item.action: path for path, item in bar().walk()}
        self.assertEqual(("File",), paths["open"])
        self.assertEqual(("Tools", "Navigate"), paths["structure"])

    def test_the_same_action_twice_is_reported(self):
        menus = bar()
        self.assertEqual([], menus.duplicates())
        menus.extend("File", "Open again", "open")
        self.assertEqual(["open"], menus.duplicates())

    def test_an_entry_with_a_when_is_there_only_when_it_fits(self):
        menu = Menu()
        menu.add("Always", "a")
        menu.add("In PHP", "b", when=lambda context: context == "php")
        self.assertEqual(["a"], [entry.action for entry in menu.shown("python")])
        self.assertEqual(["a", "b"], [entry.action for entry in menu.shown("php")])

    def test_separators_are_tidied_and_empty_submenus_left_out(self):
        menu = Menu()
        menu.separator()
        menu.add("A", "a")
        menu.separator()
        menu.add("Hidden", "h", when=lambda _c: False)
        menu.separator()
        menu.add("B", "b")
        sub = menu.group("Sub")
        sub.add("Only if", "s", when=lambda _c: False)
        menu.separator()
        shown = menu.shown()
        self.assertEqual(["a", SEPARATOR, "b"], [entry.action if isinstance(entry, Item) else entry for entry in shown])

    def test_describe_gives_the_tree_as_text(self):
        text = "\n".join(bar().describe())
        self.assertIn("Open  [open]  <Control>o", text)
        self.assertIn("Tools >", text)
        self.assertIn("  Navigate >", text)


class Thing:
    def __init__(self, *entries):
        self.entries = entries

    def context_menu(self):
        return self.entries


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.contexts = Contexts()
        editor = self.contexts.menu("editor")
        editor.add("Copy", "copy", "howl:editor-copy")
        editor.add("Paste", "paste", "howl:editor-paste")
        editor.separator()
        editor.add("Go to Definition", "definition", "word-definition", when=lambda subjects: bool(subjects))

    def actions(self, entries):
        return [entry.action if isinstance(entry, Item) else "---" for entry in entries]

    def test_the_fixed_menu_is_filtered_by_what_is_under_the_pointer(self):
        self.assertEqual(["copy", "paste"], self.actions(self.contexts.build("editor")))
        self.assertEqual(["copy", "paste", "---", "definition"], self.actions(self.contexts.build("editor", [object()])))

    def test_the_things_under_the_pointer_bring_their_own_entries_first(self):
        thing = Thing(Item("Copy selector", "copy-selector", lambda: None), ("Copy id", "copy-id", "x"))
        built = self.contexts.build("editor", [thing])
        self.assertEqual(["copy-selector", "copy-id", "---", "copy", "paste", "---", "definition"], self.actions(built))

    def test_an_action_that_is_there_twice_stays_once(self):
        built = self.contexts.build("editor", [Thing(("Copy here", "copy")), Thing(("Copy here", "copy"))])
        self.assertEqual(1, self.actions(built).count("copy"))
        self.assertEqual("Copy here", built[0].label)

    def test_a_thing_that_fails_or_gives_nonsense_brings_nothing(self):
        class Broken:
            def context_menu(self):
                raise RuntimeError("boom")

        self.assertEqual([], contributions(Broken()))
        self.assertEqual([], contributions(Thing("not an entry", 5, ("one",))))
        self.assertEqual([], contributions(object()))
        # the broken thing brings no entry, but it is under the pointer, so the entries that ask for a thing are there
        self.assertEqual(["copy", "paste", "---", "definition"], self.actions(self.contexts.build("editor", [Broken()])))

    def test_a_menu_that_was_never_made_is_empty_apart_from_what_things_bring(self):
        self.assertEqual([], self.contexts.build("tree"))
        self.assertEqual(["x"], self.actions(self.contexts.build("tree", [Thing(("X", "x"))])))

    def test_an_explicit_context_is_what_the_entries_are_asked_with(self):
        built = self.contexts.build("editor", [], context=["php"])
        self.assertIn("definition", self.actions(built))

    def test_the_names_of_the_menus(self):
        self.contexts.menu("tree")
        self.assertEqual(["editor", "tree"], self.contexts.names())


if __name__ == "__main__":
    unittest.main()
