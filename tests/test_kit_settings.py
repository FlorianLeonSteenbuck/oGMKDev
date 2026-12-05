import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.settings import Layers, Option, Options


def options():
    return Options([
        Option("indent_size", "Indent", "int", "4", group="Editor", minimum=1, maximum=16),
        Option("autosave", "Autosave", "bool", "false", group="Editor"),
        Option("theme", "Theme", "choice", "light", choices=("light", "dark"), group="Look"),
        Option("accent", "Accent", "color", "#336699", group="Look"),
        Option("title", "Title", "text", "oGMKDev"),
    ])


class OptionsTests(unittest.TestCase):
    def test_the_options_are_found_by_key_and_grouped(self):
        registry = options()
        self.assertIn("theme", registry)
        self.assertEqual("Theme", registry.get("theme").label)
        self.assertEqual(["Editor", "Look", ""], list(registry.groups()))
        self.assertEqual(["indent_size", "autosave"], [option.key for option in registry.groups()["Editor"]])

    def test_a_text_becomes_the_value_of_the_kind(self):
        registry = options()
        self.assertEqual(8, registry.parse("indent_size", " 8 "))
        self.assertIs(True, registry.parse("autosave", "On"))
        self.assertIs(False, registry.parse("autosave", "no"))
        self.assertEqual("dark", registry.parse("theme", "dark"))
        self.assertEqual("#AABBCC", registry.parse("accent", "#AABBCC"))
        self.assertEqual("anything", registry.parse("title", "anything"))

    def test_a_text_that_does_not_fit_gives_the_reason(self):
        registry = options()
        for key, text in (("indent_size", "x"), ("indent_size", "0"), ("indent_size", "99"), ("autosave", "maybe"),
                          ("theme", "blue"), ("accent", "red"), ("ghost", "1")):
            self.assertIsInstance(registry.parse(key, text), Failure, (key, text))

    def test_a_bad_option_is_refused(self):
        registry = options()
        self.assertIsInstance(registry.add(Option("theme", kind="text")), Failure)       # taken
        self.assertIsInstance(registry.add(Option("Bad Key")), Failure)                  # not a key
        self.assertIsInstance(registry.add(Option("k1", kind="number")), Failure)        # no such kind
        self.assertIsInstance(registry.add(Option("k2", kind="choice", default="a")), Failure)  # no choices
        self.assertIsInstance(registry.add(Option("k3", kind="int", default="abc")), Failure)   # default does not fit
        self.assertNotIn("k3", registry)

    def test_a_value_is_written_as_a_file_has_it(self):
        registry = options()
        self.assertEqual("true", registry.format("autosave", True))
        self.assertEqual("false", registry.format("autosave", False))
        self.assertEqual("8", registry.format("indent_size", 8))

    def test_a_list_is_a_list_of_texts_joined_by_the_separator_of_its_option(self):
        registry = Options([Option("roots", "Roots", "list", "tests,spec"),
                            Option("rules", "Rules", "list", "a=1; b=2", separator=";")])
        self.assertEqual(["tests", "spec"], registry.parse("roots", registry.get("roots").default))
        self.assertEqual(["x", "y z"], registry.parse("roots", " x , y z ,, "))
        self.assertEqual([], registry.parse("roots", ""), "a list that holds nothing is a value")
        self.assertEqual(["a=1", "b=2"], registry.parse("rules", "a=1; b=2"))
        self.assertEqual(["a,b=1"], registry.parse("rules", "a,b=1"), "a comma is no separator of the rules")
        self.assertEqual("x,y", registry.format("roots", ["x", "y"]))
        self.assertEqual("a=1;b=2", registry.format("rules", ("a=1", "b=2")))
        self.assertEqual("", registry.format("roots", []))

    def test_an_option_names_the_ui_that_shows_it_and_the_kit_knows_no_names(self):
        registry = Options([Option("volume", "Volume", "int", "5", ui="dial"), Option("title", "Title", "text", "t")])
        self.assertEqual("dial", registry.get("volume").ui)
        self.assertEqual("", registry.get("title").ui, "none named: the dialog picks the one that fits the kind")
        self.assertEqual(5, registry.parse("volume", "5"))


class LayersTests(unittest.TestCase):
    def setUp(self):
        self.layers = Layers(options())

    def test_the_default_is_the_text_without_a_layer(self):
        self.assertEqual("4", self.layers.text("indent_size"))
        self.assertEqual(4, self.layers.value("indent_size"))
        self.assertEqual("default", self.layers.source("indent_size"))

    def test_the_nearest_layer_wins(self):
        self.layers.fill("global", {"indent_size": "2", "theme": "dark"})
        self.layers.fill("project", {"indent_size": "3"})
        self.assertEqual(3, self.layers.value("indent_size"))
        self.assertEqual("project", self.layers.source("indent_size"))
        self.assertEqual("dark", self.layers.value("theme"))
        self.assertEqual("global", self.layers.source("theme"))
        self.layers.fill("file", {"indent_size": "8"})
        self.assertEqual(8, self.layers.value("indent_size"))

    def test_put_checks_the_text_and_remove_gives_the_value_back(self):
        self.assertIsNone(self.layers.put("project", "indent_size", "6"))
        self.assertIsInstance(self.layers.put("project", "indent_size", "six"), Failure)
        self.assertEqual(6, self.layers.value("indent_size"))
        self.assertTrue(self.layers.remove("project", "indent_size"))
        self.assertFalse(self.layers.remove("project", "indent_size"))
        self.assertEqual(4, self.layers.value("indent_size"))

    def test_a_text_that_does_not_fit_falls_back_to_the_default(self):
        self.layers.fill("global", {"indent_size": "lots"})  # a hand-edited file
        self.assertEqual(4, self.layers.value("indent_size"))
        self.assertEqual("lots", self.layers.text("indent_size"))

    def test_keys_that_are_no_option_are_kept_for_their_owner(self):
        self.layers.fill("global", {"someone_elses": "x"})
        self.assertEqual("x", self.layers.text("someone_elses"))
        self.assertIsNone(self.layers.value("someone_elses"))
        self.assertIsNone(self.layers.put("project", "another", "y"))
        self.assertIsNone(self.layers.text("never_set"))

    def test_effective_gives_every_option(self):
        self.layers.fill("global", {"theme": "dark"})
        effective = self.layers.effective()
        self.assertEqual("dark", effective["theme"])
        self.assertEqual("4", effective["indent_size"])
        self.assertEqual(5, len(effective))

    def test_an_unknown_layer_is_an_error_and_the_order_can_be_chosen(self):
        with self.assertRaises(KeyError):
            self.layers.fill("session", {})
        layers = Layers(options(), order=("low", "high"))
        layers.fill("low", {"theme": "dark"})
        layers.fill("high", {"theme": "light"})
        self.assertEqual("light", layers.value("theme"))


if __name__ == "__main__":
    unittest.main()
