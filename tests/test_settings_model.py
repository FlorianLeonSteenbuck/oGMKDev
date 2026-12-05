"""The settings model: the category tree, the search, the typed values, the colours, the pairs and the lists, and how each
setting is shown (its UI reference). A text that is not a valid value comes back as a Failure, a return value. It leaves the model as
it was, and nothing is raised for it."""

import unittest
from dataclasses import replace

from ogmkdev import folderconfig
from ogmkdev import settings as S
from ogmkdev.othersettings import (ColorPickerProvider, PairsProvider, PreStoredSettings, SettingsTyp,
                                   StringLineProvider, StringListProvider)
from ogmkdev.outcome import Failure, failed, then
from ogmkdev.todos import STYLED_KEYWORDS


class FailureTests(unittest.TestCase):
    def test_a_failure_is_text_with_its_reason(self):
        result = failed("not a number")
        self.assertIsInstance(result, Failure)
        self.assertEqual(result, "not a number")

    def test_then_applies_to_a_value_and_passes_a_failure_through(self):
        self.assertEqual(then(3, lambda n: n * 10), 30)
        passed = then(failed("bad"), lambda n: n * 10)
        self.assertIsInstance(passed, Failure)
        self.assertEqual(passed, "bad")


class CategoryTreeTests(unittest.TestCase):
    def test_categories_nest_to_the_depth_of_their_paths(self):
        tree = S.category_tree()
        names = [node["name"] for node in tree]
        self.assertIn("Diagnostics", names)
        diagnostics = next(node for node in tree if node["name"] == "Diagnostics")
        php = next(node for node in diagnostics["children"] if node["name"] == "PHP")
        self.assertEqual(php["path"], "Diagnostics / PHP")
        self.assertEqual({s.key for s in php["settings"]},
                         {"ogmkdev_diagnostic_php_function", "ogmkdev_diagnostic_php_partial_application"})

    def test_every_setting_sits_in_exactly_one_node(self):
        found = []

        def walk(nodes):
            for node in nodes:
                found.extend(node["settings"])
                walk(node["children"])

        walk(S.category_tree())
        self.assertEqual(sorted(s.key for s in found), sorted(s.key for s in S.SCHEMA))

    def test_a_category_contains_its_children(self):
        setting = S.SETTINGS_BY_KEY["ogmkdev_diagnostic_php_function"]
        self.assertTrue(S.in_category(setting, "Diagnostics"))
        self.assertTrue(S.in_category(setting, "Diagnostics / PHP"))
        self.assertFalse(S.in_category(setting, "Diagnostics / Style"))
        self.assertFalse(S.in_category(setting, "Diagnostic"))  # a prefix of a word is no category


class SearchTests(unittest.TestCase):
    def test_an_empty_query_finds_every_setting(self):
        self.assertEqual(len(S.search("")), len(S.SCHEMA))

    def test_every_word_must_occur_ignoring_case(self):
        keys = [s.key for s in S.search("DIAGNOSTIC php")]
        self.assertIn("ogmkdev_diagnostic_php_function", keys)
        self.assertNotIn("ogmkdev_diagnostic_css_braces", keys)

    def test_the_label_the_key_and_the_category_are_searched(self):
        self.assertIn("ogmkdev_change_color_added", [s.key for s in S.search("added")])
        self.assertIn("indent_size", [s.key for s in S.search("indent_size")])
        self.assertIn("indent_style", [s.key for s in S.search("Indentation")])


class ParseTests(unittest.TestCase):
    def test_a_valid_text_gives_its_value(self):
        self.assertEqual(S.parse_value(S.SETTINGS_BY_KEY["indent_size"], "2"), 2)
        self.assertIs(S.parse_value(S.SETTINGS_BY_KEY["trim_trailing_whitespace"], "TRUE"), True)

    def test_an_invalid_text_is_a_failure_with_its_reason(self):
        result = S.parse_value(S.SETTINGS_BY_KEY["indent_size"], "two")
        self.assertIsInstance(result, Failure)
        self.assertIn("whole number", result)
        self.assertIsInstance(S.parse_value(S.SETTINGS_BY_KEY["insert_final_newline"], "maybe"), Failure)

    def test_the_lenient_reading_of_a_file_falls_back_to_the_default(self):
        self.assertEqual(S.typed_value(S.SETTINGS_BY_KEY["indent_size"], "two"), 4)
        self.assertIs(S.typed_value(S.SETTINGS_BY_KEY["insert_final_newline"], "maybe"), True)

    def test_a_colour_is_checked_and_kept_in_capitals(self):
        colour = S.SETTINGS_BY_KEY["ogmkdev_change_color_added"]
        self.assertEqual(S.parse_value(colour, "#3fb950"), "#3FB950")
        self.assertIsInstance(S.parse_value(colour, "green"), Failure)
        self.assertIsInstance(S.parse_value(colour, "#3FB95"), Failure)

    def test_pairs_are_keyword_and_priority(self):
        todo = S.SETTINGS_BY_KEY["ogmkdev_todo_keywords"]
        self.assertEqual(S.parse_value(todo, "FIXME:1, TODO:3"), [("FIXME", 1), ("TODO", 3)])
        self.assertEqual(S.parse_value(todo, ""), [])
        for text in ("FIXME", "FIXME:high", ":1", "1X:2"):
            self.assertIsInstance(S.parse_value(todo, text), Failure, text)


class ModelTests(unittest.TestCase):
    def test_every_default_fits_its_provider(self):
        model = S.build_model({})
        self.assertEqual(S.model_values(model), {s.key: s.default for s in S.SCHEMA})

    def test_values_survive_the_round_trip_through_the_model(self):
        model = S.build_model({"ogmkdev_appearance": "dark", "trim_trailing_whitespace": "true", "tab_width": "2"})
        values = S.model_values(model)
        self.assertEqual(values["ogmkdev_appearance"], "dark")
        self.assertEqual(values["trim_trailing_whitespace"], "true")
        self.assertEqual(values["tab_width"], "2")

    def test_a_colour_and_pairs_are_held_by_their_providers(self):
        model = S.build_model({"ogmkdev_change_color_added": "#112233", "ogmkdev_todo_keywords": "BUG:9"})
        providers = model.get_setting_providers()
        self.assertIsInstance(providers["ogmkdev_change_color_added"], ColorPickerProvider)
        self.assertIsInstance(providers["ogmkdev_todo_keywords"], PairsProvider)
        self.assertEqual(model.get_color("ogmkdev_change_color_added"), "#112233")
        self.assertEqual(model.get_pairs("ogmkdev_todo_keywords"), [("BUG", 9)])

    def test_a_bad_colour_or_pairs_text_leaves_the_model_as_it_was(self):
        model = S.build_model({"ogmkdev_change_color_added": "#112233", "ogmkdev_todo_keywords": "BUG:9"})
        colour = S.SETTINGS_BY_KEY["ogmkdev_change_color_added"]
        pairs = S.SETTINGS_BY_KEY["ogmkdev_todo_keywords"]
        self.assertIsInstance(S.set_model_text(model, colour, "red"), Failure)
        self.assertIsInstance(S.set_model_text(model, pairs, "BUG"), Failure)
        self.assertEqual(S.model_text(model, colour), "#112233")
        self.assertEqual(S.model_text(model, pairs), "BUG:9")

    def test_a_bad_text_leaves_the_model_as_it_was(self):
        model = S.build_model({"indent_size": "8"})
        setting = S.SETTINGS_BY_KEY["indent_size"]
        self.assertIsInstance(S.set_model_text(model, setting, "abc"), Failure)
        self.assertEqual(model.get("indent_size"), 8)
        self.assertEqual(S.set_model_text(model, setting, "2"), 2)
        self.assertEqual(model.get("indent_size"), 2)

    def test_pairs_are_stored_as_a_copy(self):
        model = S.build_model({})
        pairs = [("BUG", 2)]
        model.set_pairs("ogmkdev_todo_keywords", pairs)
        pairs.append(("LATER", 1))
        self.assertEqual(model.get_pairs("ogmkdev_todo_keywords"), [("BUG", 2)])

    def test_a_missing_value_reads_as_the_default(self):
        self.assertEqual(S.model_text(PreStoredSettings({}), S.SETTINGS_BY_KEY["indent_size"]), "4")

    def test_the_text_of_a_value_of_another_type_is_the_default(self):
        self.assertEqual(S.text_value(S.SETTINGS_BY_KEY["indent_size"], ["x"]), "4")


def setting_of(kind, default="", choices=(), **more):
    """A setting of the kind, for the tests that need one the schema does not have."""
    return S.Setting("k", "A setting", "Group", kind, default, tuple(choices), **more)


class RowsTests(unittest.TestCase):
    """A setting that is a list: the text of the file and the rows the dialog shows are the same value."""

    def test_a_text_is_split_into_rows_and_the_rows_make_the_text(self):
        names = S.SETTINGS_BY_KEY["ogmkdev_test_roots"]
        self.assertEqual(S.rows_of(names, "tests, test ,spec"), ["tests", "test", "spec"])
        self.assertEqual(S.text_of_rows(names, ["tests", " test ", "", "spec"]), "tests,test,spec")
        self.assertEqual(S.rows_of(names, ""), [])
        self.assertEqual(S.rows_of(names, " , ,"), [], "blank rows are no rows")
        self.assertEqual(S.text_of_rows(names, []), "")
        self.assertEqual(S.text_of_rows(names, ["", "  "]), "")

    def test_the_rules_are_separated_by_semicolons_so_a_name_keeps_its_comma(self):
        rules = S.SETTINGS_BY_KEY["ogmkdev_folder_rules"]
        self.assertEqual(S.rows_of(rules, "web=assets; docs=none;*_api=build"), ["web=assets", "docs=none", "*_api=build"])
        self.assertEqual(S.rows_of(rules, "a,b=test; c=build"), ["a,b=test", "c=build"])
        self.assertEqual(S.text_of_rows(rules, ["web=assets", "docs=none"]), "web=assets; docs=none")

    def test_the_attached_folders_and_the_keywords_are_rows_too(self):
        attached = S.SETTINGS_BY_KEY[S.ATTACHED_KEY]
        self.assertEqual(S.rows_of(attached, "../lib, /opt/shared"), ["../lib", "/opt/shared"])
        self.assertEqual(S.text_of_rows(attached, ["../lib", "/opt/shared"]), "../lib, /opt/shared")
        keywords = S.SETTINGS_BY_KEY["ogmkdev_todo_keywords"]
        self.assertEqual(S.rows_of(keywords, "FIXME:1,TODO:3"), ["FIXME:1", "TODO:3"])
        self.assertEqual(S.text_of_rows(keywords, ["FIXME:1", "TODO:3"]), "FIXME:1,TODO:3")

    def test_a_list_is_parsed_formatted_and_defaulted_as_its_rows(self):
        names = S.SETTINGS_BY_KEY["ogmkdev_test_roots"]
        self.assertEqual(S.parse_value(names, "a, b"), ["a", "b"])
        self.assertEqual(S.parse_value(names, ""), [])
        self.assertEqual(S.text_value(names, ["a", "b"]), "a,b")
        self.assertEqual(S.default_value(names), ["tests", "test", "spec"])
        self.assertEqual(S.default_value(S.SETTINGS_BY_KEY["ogmkdev_source_roots"]), [])
        self.assertEqual(S.typed_value(names, "x"), ["x"])

    def test_the_model_holds_a_list_with_its_list_provider_and_an_empty_one_too(self):
        model = S.build_model({"ogmkdev_exclude": "", "ogmkdev_test_roots": "e2e, unit"})
        providers = model.get_setting_providers()
        self.assertIsInstance(providers["ogmkdev_exclude"], StringListProvider)
        self.assertEqual(model.get_list("ogmkdev_exclude"), [], "a list that holds nothing is a value")
        self.assertEqual(model.get_list("ogmkdev_test_roots"), ["e2e", "unit"])
        self.assertEqual(S.model_text(model, S.SETTINGS_BY_KEY["ogmkdev_exclude"]), "")
        self.assertEqual(S.model_text(model, S.SETTINGS_BY_KEY["ogmkdev_test_roots"]), "e2e,unit")

    def test_a_text_put_into_the_model_becomes_its_rows(self):
        model = S.build_model({})
        names = S.SETTINGS_BY_KEY["ogmkdev_test_roots"]
        self.assertEqual(S.set_model_text(model, names, "spec, , e2e"), ["spec", "e2e"])
        self.assertEqual(model.get_list("ogmkdev_test_roots"), ["spec", "e2e"])
        self.assertEqual(S.set_model_text(model, names, ""), [])
        self.assertEqual(S.model_text(model, names), "")

    def test_the_rules_are_held_as_a_list_too(self):
        model = S.build_model({"ogmkdev_folder_rules": "web=assets; docs=none"})
        rules = S.SETTINGS_BY_KEY["ogmkdev_folder_rules"]
        self.assertEqual(model.get_list("ogmkdev_folder_rules"), ["web=assets", "docs=none"])
        self.assertEqual(S.set_model_text(model, rules, "web=build"), ["web=build"])
        self.assertEqual(S.model_text(model, rules), "web=build")

    def test_a_value_that_is_no_list_stands_in_as_the_default_text(self):
        names = S.SETTINGS_BY_KEY["ogmkdev_test_roots"]
        self.assertEqual(S.text_value(names, 3), names.default)
        self.assertEqual(S.text_value(names, ["a", 1]), names.default)


class UiReferenceTests(unittest.TestCase):
    """How a setting is shown is its UI reference: the one it names, or the one that fits its type and its choices."""

    @staticmethod
    def ui(key):
        return S.ui_of(S.SETTINGS_BY_KEY[key])

    def test_a_kind_has_the_reference_that_fits_it(self):
        self.assertEqual(self.ui("indent_size"), "spin")
        self.assertEqual(self.ui("trim_trailing_whitespace"), "switch")
        self.assertEqual(self.ui("ogmkdev_change_color_added"), "colour")
        self.assertEqual(self.ui("ogmkdev_todo_keywords"), "pairs")
        self.assertEqual(self.ui("ogmkdev_exclude"), "rows")
        self.assertEqual(self.ui("ogmkdev_test_roots"), "rows")
        self.assertEqual(self.ui("ogmkdev_folder_rules"), "rules")
        self.assertEqual(self.ui(S.ATTACHED_KEY), "folders")
        self.assertEqual(S.ui_of(setting_of("text")), "entry")

    def test_a_choice_is_a_switch_buttons_or_a_drop_down_by_what_it_offers(self):
        self.assertEqual(self.ui("ogmkdev_cursor_blink"), "switch", "on or off")
        self.assertEqual(self.ui("ogmkdev_cursor_style"), "segmented", "three short words")
        self.assertEqual(self.ui("indent_style"), "segmented")
        self.assertEqual(self.ui("end_of_line"), "segmented")
        self.assertEqual(self.ui("charset"), "segmented", "UTF-8 BOM is short enough")
        self.assertEqual(self.ui("ogmkdev_diagnostic_php_function"), "segmented", "the four severities")
        self.assertGreater(len(S.PHP_VERSIONS), S.SEGMENT_CHOICES)
        self.assertEqual(self.ui("ogmkdev_dialect"), "dropdown", "too many for buttons")

    def test_the_buttons_need_two_to_four_short_choices(self):
        def reference(*choices):
            return S.ui_of(setting_of("choice", choices[0], choices))

        self.assertEqual(reference("a", "b"), "segmented")
        self.assertEqual(reference("a", "b", "c", "d"), "segmented")
        self.assertEqual(reference("a", "b", "c", "d", "e"), "dropdown", "more than four")
        self.assertEqual(reference("a"), "dropdown", "one choice is nothing to press")
        self.assertEqual(reference("a", "a-choice-too-long"), "dropdown", "words too wide for a button")
        self.assertEqual(reference("on", "off"), "switch")

    def test_a_setting_that_names_a_reference_has_it(self):
        flag = setting_of("bool", "true", ui="check")
        self.assertEqual(S.ui_of(flag), "check")
        self.assertEqual(S.ui_of(replace(flag, ui="")), "switch")
        self.assertEqual(S.ui_of(setting_of("int", "3", ui="dial")), "dial", "the name is the dialog's to know, not the model's")

    def test_the_type_of_a_setting_is_the_type_of_its_provider(self):
        providers = S.build_model({}).get_setting_providers()
        for setting in S.SCHEMA:
            self.assertIs(S.typ_of(setting), providers[setting.key].typ, setting.key)
        self.assertIs(S.typ_of(S.SETTINGS_BY_KEY["ogmkdev_exclude"]), SettingsTyp.LIST)
        self.assertIs(S.typ_of(S.SETTINGS_BY_KEY["ogmkdev_folder_rules"]), SettingsTyp.LIST)
        self.assertIs(S.typ_of(S.SETTINGS_BY_KEY[S.ATTACHED_KEY]), SettingsTyp.TEXT_LINE)
        self.assertIsInstance(providers[S.ATTACHED_KEY], StringLineProvider)

    def test_every_kind_of_the_schema_has_a_type_and_every_type_a_reference(self):
        for setting in S.SCHEMA:
            self.assertIn(setting.kind, S.TYP_OF_KIND, setting.key)
        for typ in set(S.TYP_OF_KIND.values()):
            self.assertIn(typ, S.UI_OF_TYP, typ.name)

    def test_the_words_of_a_choice_are_worded(self):
        self.assertEqual(S.choice_label("crlf"), "CRLF")
        self.assertEqual(S.choice_label("utf-8-bom"), "UTF-8 BOM")
        self.assertEqual(S.choice_label("space"), "Spaces")
        self.assertEqual(S.choice_label("none"), "No role")
        self.assertEqual(S.choice_label("warning"), "Warning", "the first letter in capitals")
        self.assertEqual(S.choice_label(""), "")

    def test_the_roles_of_a_rule_are_those_of_the_explorer_and_none(self):
        self.assertEqual(S.RULE_ROLES, folderconfig.ROLE_ORDER + ("none",))
        self.assertEqual(S.SETTINGS_BY_KEY["ogmkdev_folder_rules"].choices, S.RULE_ROLES)


class PanelTests(unittest.TestCase):
    """A panel is a part of a category that is no setting: it holds no value, and shows or edits settings."""

    def test_the_explorer_is_the_top_of_file_tree_in_the_project_settings_only(self):
        found = S.panels_in("File Tree", "project")
        self.assertEqual([panel.key for panel in found], ["ogmkdev_file_tree"])
        self.assertEqual(found[0].ui, "explorer")
        self.assertEqual(S.panels_in("File Tree", "global"), [])
        self.assertEqual(S.panels_in("File Tree / Folders", "project"), [], "a page below File Tree is not its top")
        self.assertEqual(S.panels_in("Editor", "project"), [])

    def test_the_explorer_edits_the_folder_settings_and_the_attached_folders(self):
        explorer = S.PANELS_BY_KEY["ogmkdev_file_tree"]
        self.assertEqual(set(explorer.members), set(folderconfig.KEYS) | {S.ATTACHED_KEY})

    def test_a_style_preview_stands_in_the_category_of_its_keyword(self):
        found = S.panels_in("Colors / TODO / FIXME", "global")
        self.assertEqual([panel.key for panel in found], ["ogmkdev_todo_fixme_preview"])
        panel = found[0]
        self.assertEqual((panel.ui, panel.sample), ("textstyle", "FIXME"))
        self.assertEqual(panel.members, tuple("ogmkdev_todo_fixme_" + name for name in (
            "color_text", "color_background", "bold", "italic", "underline", "strike_through")))
        self.assertEqual(len(S.panels_in("Colors / TODO", "global")), 1 + len(STYLED_KEYWORDS))
        other = S.panels_in("Colors / TODO / Other keywords", "global")[0]
        self.assertEqual(other.sample, "BUG", "the keywords without a style of their own look like this one")

    def test_every_member_of_a_panel_is_a_setting_of_the_schema_and_a_panel_is_no_setting(self):
        for panel in S.PANELS:
            for key in panel.members:
                self.assertIn(key, S.SETTINGS_BY_KEY, (panel.key, key))
        self.assertFalse({panel.key for panel in S.PANELS} & set(S.SETTINGS_BY_KEY))
        self.assertEqual(set(S.PANELS_BY_KEY), {panel.key for panel in S.PANELS})

    def test_a_panel_stands_before_the_first_setting_of_its_group(self):
        shown = [S.SETTINGS_BY_KEY[key] for key in ("ogmkdev_todo_fixme_color_text", "ogmkdev_todo_fixme_bold")]
        panel = S.PANELS_BY_KEY["ogmkdev_todo_fixme_preview"]
        self.assertEqual(S.page_order(shown, [panel]), [panel] + shown)

    def test_the_explorer_stands_above_the_lists_of_the_folders_below_file_tree(self):
        shown = [setting for setting in S.SCHEMA if S.in_category(setting, "File Tree")]
        order = S.page_order(shown, S.panels_in("File Tree", "project"))
        self.assertEqual(order[0].key, "ogmkdev_file_tree")
        self.assertEqual([item.key for item in order[1:]], [setting.key for setting in shown])

    def test_a_panel_without_a_setting_of_its_group_stands_on_top_in_its_order(self):
        first, second = S.Panel("p", "P", "Nowhere", "explorer"), S.Panel("q", "Q", "Nowhere", "explorer")
        shown = [S.SETTINGS_BY_KEY["indent_size"]]
        self.assertEqual(S.page_order(shown, [first, second]), [first, second, shown[0]])
        self.assertEqual(S.page_order([], [first]), [first])
        self.assertEqual(S.page_order(shown, []), shown)


if __name__ == "__main__":
    unittest.main()
