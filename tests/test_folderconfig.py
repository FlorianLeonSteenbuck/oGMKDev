"""The folder configuration of a project: what a choice for a folder (a role, no role, ignored, automatic) changes in the settings,
and how the workspace reads the settings back. A rule of a folder applies to everything below it; the first rule that matches wins;
what is ignored is not shown. No GTK is needed."""

import os
import tempfile
import unittest

from ogmkdev import folderconfig as config
from ogmkdev.workspace import DEFAULT_EXCLUDES, ROLES, Workspace

DEFAULT_PROPS = {"ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES), "ogmkdev_folder_rules": "", "ogmkdev_test_roots": "tests,test,spec"}


class ProjectCase(unittest.TestCase):
    """A project folder with a few folders, files and dot-folders in it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = os.path.realpath(self.temp.name)
        for folder in ("src/app/models", "src/tests", "tests/unit", "vendor/lib", "web/css", ".hidden/x", "docs"):
            os.makedirs(os.path.join(self.root, folder))
        for name in ("README.md", "composer.lock", "src/app/App.php", "vendor/lib/Lib.php", "web/css/site.css"):
            with open(os.path.join(self.root, name), "w", encoding="utf-8") as handle:
                handle.write("x\n")

    def path(self, relative):
        return os.path.join(self.root, relative)

    def workspace(self, **props):
        return Workspace.from_properties([self.root], {**DEFAULT_PROPS, **props})

    def role(self, relative, **props):
        return self.workspace(**props).role(self.path(relative))


class RuleScopeTests(ProjectCase):
    def test_a_rule_applies_to_the_folder_it_names_and_to_everything_below_it(self):
        for relative in ("web", "web/css"):
            self.assertEqual("assets", self.role(relative, ogmkdev_folder_rules="web=assets"), relative)
        self.assertIsNone(self.role("docs", ogmkdev_folder_rules="web=assets"))

    def test_a_rule_of_a_folder_further_down_wins_over_the_rule_above(self):
        props = {"ogmkdev_folder_rules": "web=assets; web/css=build"}
        self.assertEqual("assets", self.role("web", **props))
        self.assertEqual("build", self.role("web/css", **props))

    def test_a_rule_beats_the_default_names_below_it(self):
        # src/tests is a test folder by its name; the person said that src is build
        self.assertEqual("test", self.role("src/tests"))
        self.assertEqual("build", self.role("src/tests", ogmkdev_folder_rules="src=build"))

    def test_no_role_applies_below_too(self):
        # tests=none was not enough before: the folders below tests were test folders again by the name tests in their path
        self.assertIsNone(self.role("tests", ogmkdev_folder_rules="tests=none"))
        self.assertIsNone(self.role("tests/unit", ogmkdev_folder_rules="tests=none"))

    def test_the_first_rule_that_matches_wins(self):
        self.assertEqual("build", self.role("web", ogmkdev_folder_rules="web=build; web=assets"))
        self.assertEqual("assets", self.role("web", ogmkdev_folder_rules="we*=assets; web=build"))

    def test_a_pattern_matches_the_name_or_the_path_as_before(self):
        self.assertEqual("assets", self.role("web/css", ogmkdev_folder_rules="cs?=assets"))
        self.assertEqual("assets", self.role("web/css", ogmkdev_folder_rules="web/c*=assets"))

    def test_the_names_decide_without_a_rule(self):
        self.assertEqual("test", self.role("tests"))
        self.assertEqual("test", self.role("tests/unit"))
        self.assertEqual("source", self.role("src"))
        self.assertIsNone(self.role("docs"))


class WhatHidesTests(ProjectCase):
    def test_excluded_by_names_the_entries_that_hide_a_path(self):
        workspace = self.workspace()
        self.assertEqual(("vendor",), workspace.excluded_by(self.path("vendor")))
        self.assertEqual(("vendor",), workspace.excluded_by(self.path("vendor/lib/Lib.php")))
        self.assertEqual((), workspace.excluded_by(self.path("web")))
        self.assertEqual((), workspace.excluded_by(self.path(".hidden")), "a dot-folder is hidden, but not by an entry")

    def test_a_pattern_and_a_path_hide_too(self):
        workspace = self.workspace(ogmkdev_exclude="*.lock,web/css")
        self.assertEqual(("*.lock",), workspace.excluded_by(self.path("composer.lock")))
        self.assertEqual(("web/css",), workspace.excluded_by(self.path("web/css/site.css")))
        self.assertEqual((), workspace.excluded_by(self.path("web")))

    def test_the_project_folder_itself_is_never_hidden(self):
        self.assertEqual((), self.workspace(ogmkdev_exclude="*").excluded_by(self.root))

    def test_decide_says_why(self):
        workspace = self.workspace(ogmkdev_folder_rules="web=assets")
        reasons = {relative: workspace.decide(self.path(relative)) for relative in
                   ("web", "web/css", "tests", "src", "docs", "vendor", ".hidden", "README.md", "src/app")}
        self.assertEqual("assets", reasons["web"][0])
        self.assertIn("web=assets", reasons["web"][1])
        self.assertEqual("assets", reasons["web/css"][0])
        self.assertIn("web", reasons["web/css"][1], "the reason names the folder the rule is from")
        self.assertIn("below", reasons["web/css"][1])
        self.assertEqual("test", reasons["tests"][0])
        self.assertIn("tests", reasons["tests"][1])
        self.assertEqual("source", reasons["src"][0])
        self.assertEqual("source", reasons["src/app"][0])
        self.assertEqual((None, "no rule and no name gives it a role"), reasons["docs"])
        self.assertEqual(None, reasons["vendor"][0])
        self.assertIn("'vendor'", reasons["vendor"][1])
        self.assertIn("dot", reasons[".hidden"][1])
        self.assertEqual(None, reasons["README.md"][0])
        self.assertIn("file", reasons["README.md"][1])


class RulesTextTests(unittest.TestCase):
    def test_a_rule_goes_first_and_replaces_the_rule_the_folder_has(self):
        self.assertEqual("web=build", config.rules_with("", "web", "build"))
        self.assertEqual("web=test; *_api=build", config.rules_with("*_api=build; web=assets", "web", "test"))

    def test_auto_drops_the_rule_of_the_folder_and_nothing_else(self):
        self.assertEqual("*_api=build", config.rules_with("web=assets; *_api=build", "web", "auto"))
        self.assertEqual("", config.rules_with("web=assets", "web", "auto"))
        self.assertEqual("", config.rules_with("", "web", "auto"))

    def test_entries_that_do_not_parse_stay(self):
        self.assertEqual("web=test; broken; x=unknown", config.rules_with("broken; x=unknown", "web", "test"))

    def test_a_name_with_pattern_characters_is_escaped(self):
        self.assertEqual("a[[]1]=build", config.rules_with("", "a[1]", "build"))
        self.assertEqual("[*]x=none", config.rules_with("", "*x", "none"))
        workspace = Workspace.from_properties([], {"ogmkdev_folder_rules": config.rules_with("", "a[1]", "build")})
        self.assertEqual((("a[[]1]", "build"),), workspace.rules)

    def test_a_rule_the_person_wrote_without_escape_is_the_rule_of_the_folder_too(self):
        self.assertEqual("src=build", config.rules_with("src=test", "src", "build"))


class ChoiceTests(ProjectCase):
    def apply(self, relative, choice, **props):
        workspace = self.workspace(**props)
        return config.apply_choice(workspace, {**DEFAULT_PROPS, **props}, self.path(relative), choice)

    def settle(self, relative, choice, **props):
        """The workspace after the choice was applied to the settings."""
        change = self.apply(relative, choice, **props)
        return self.workspace(**{**props, **change.values}), change

    def test_a_role_becomes_a_rule_of_the_folder(self):
        change = self.apply("web", "assets")
        self.assertEqual({"ogmkdev_folder_rules": "web=assets"}, change.values)
        workspace, _ = self.settle("web", "assets")
        self.assertEqual("assets", workspace.role(self.path("web")))
        self.assertEqual("assets", workspace.role(self.path("web/css")), "everything below takes it too")

    def test_choosing_again_replaces_the_rule(self):
        workspace, _ = self.settle("web", "build", ogmkdev_folder_rules="web=assets")
        self.assertEqual("build", workspace.role(self.path("web")))
        self.assertEqual({"ogmkdev_folder_rules": "web=build"}, self.apply("web", "build", ogmkdev_folder_rules="web=assets").values)

    def test_no_role_makes_a_test_folder_plain(self):
        workspace, _ = self.settle("tests", "none")
        self.assertIsNone(workspace.role(self.path("tests")))
        self.assertIsNone(workspace.role(self.path("tests/unit")))

    def test_automatic_goes_back_to_the_names(self):
        workspace, change = self.settle("tests", "auto", ogmkdev_folder_rules="tests=none")
        self.assertEqual("test", workspace.role(self.path("tests")))
        self.assertEqual({"ogmkdev_folder_rules": ""}, change.values)

    def test_the_choice_that_changes_nothing_changes_no_setting(self):
        self.assertEqual({}, self.apply("docs", "auto").values)
        self.assertEqual({}, self.apply("web", "assets", ogmkdev_folder_rules="web=assets").values)
        self.assertEqual({}, self.apply("vendor", "ignored").values, "it is ignored by its name already")

    def test_ignored_adds_the_path_and_hides_everything_below(self):
        change = self.apply("web/css", "ignored")
        self.assertEqual({"ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES) + ",web/css"}, change.values)
        workspace, _ = self.settle("web/css", "ignored")
        self.assertTrue(workspace.is_hidden(self.path("web/css")))
        self.assertTrue(workspace.is_hidden(self.path("web/css/site.css")))
        self.assertFalse(workspace.is_hidden(self.path("web")))
        self.assertIsNone(workspace.role(self.path("web/css")))

    def test_a_file_can_be_ignored(self):
        workspace, change = self.settle("composer.lock", "ignored")
        self.assertTrue(workspace.is_hidden(self.path("composer.lock")))
        self.assertIn("composer.lock", change.values["ogmkdev_exclude"])

    def test_a_file_has_no_role(self):
        change = self.apply("README.md", "source")
        self.assertEqual({}, change.values)
        self.assertEqual(1, len(change.notes))
        self.assertEqual({}, self.apply("README.md", "auto").values)

    def test_a_role_shows_what_was_ignored_and_says_what_else_that_shows(self):
        workspace, change = self.settle("vendor", "source")
        self.assertFalse(workspace.is_hidden(self.path("vendor")))
        self.assertEqual("source", workspace.role(self.path("vendor")))
        self.assertNotIn("vendor", change.values["ogmkdev_exclude"].split(","))
        self.assertEqual(1, len(change.notes))
        self.assertIn("'vendor'", change.notes[0])
        self.assertIn("not only this one", change.notes[0])

    def test_showing_a_path_that_was_ignored_by_its_path_has_no_note(self):
        props = {"ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES) + ",web/css"}
        workspace, change = self.settle("web/css", "auto", **props)
        self.assertFalse(workspace.is_hidden(self.path("web/css")))
        self.assertEqual((), change.notes)

    def test_showing_a_file_ignored_by_a_pattern_drops_the_pattern(self):
        props = {"ogmkdev_exclude": "*.lock,vendor"}
        workspace, change = self.settle("composer.lock", "auto", **props)
        self.assertFalse(workspace.is_hidden(self.path("composer.lock")))
        self.assertEqual("vendor", change.values["ogmkdev_exclude"])
        self.assertIn("'*.lock'", change.notes[0])

    def test_the_project_folder_and_paths_outside_it_change_nothing(self):
        self.assertEqual(config.Change({}, ()), self.apply(".", "build"))
        self.assertEqual(config.Change({}, ()), config.apply_choice(self.workspace(), DEFAULT_PROPS, os.path.dirname(self.root), "build"))

    def test_a_dot_folder_and_what_is_in_it_have_nothing_to_choose(self):
        for relative in (".hidden", ".hidden/x"):
            for choice in config.CHOICES:
                with self.subTest(relative=relative, choice=choice):
                    change = self.apply(relative, choice)
                    self.assertEqual({}, change.values)
                    self.assertEqual((config.DOT_NOTE,), change.notes)
        workspace = self.workspace()
        self.assertEqual(config.Change({}, (config.DOT_NOTE,)),
                         config.apply_visibility(workspace, DEFAULT_PROPS, self.path(".hidden"), True))

    def test_an_unknown_choice_is_refused(self):
        with self.assertRaises(ValueError):
            self.apply("web", "purple")

    def test_choice_of_tells_what_a_folder_has_now(self):
        workspace = self.workspace(ogmkdev_folder_rules="web=assets; tests=none")
        self.assertEqual("assets", config.choice_of(workspace, self.path("web")))
        self.assertEqual("none", config.choice_of(workspace, self.path("tests")))
        self.assertEqual("auto", config.choice_of(workspace, self.path("web/css")), "it only takes the role of web")
        self.assertEqual("auto", config.choice_of(workspace, self.path("src")))
        self.assertEqual("ignored", config.choice_of(workspace, self.path("vendor")))
        self.assertEqual("auto", config.choice_of(workspace, self.root))
        for choice in config.CHOICES:
            settled, _ = self.settle("docs", choice) if choice != "auto" else (workspace, None)
            if choice in ("none", "source", "test", "build", "artifacts", "assets", "ignored"):
                self.assertEqual(choice, config.choice_of(settled, self.path("docs")), choice)


class DescribeTests(ProjectCase):
    def test_the_line_says_the_role_whether_it_is_shown_and_what_decides(self):
        workspace = self.workspace(ogmkdev_folder_rules="web=assets")
        self.assertEqual("web: assets, shown; rule 'web=assets'", config.describe(workspace, self.path("web")))
        self.assertTrue(config.describe(workspace, self.path("web/css")).startswith("web/css: assets, shown; rule 'web=assets'"))
        self.assertEqual("docs: no role, shown; no rule and no name gives it a role", config.describe(workspace, self.path("docs")))
        self.assertTrue(config.describe(workspace, self.path("vendor")).startswith("vendor: not shown, ignored by 'vendor'"))
        self.assertIn("project", config.describe(workspace, self.root))
        self.assertIn("outside", config.describe(workspace, os.path.dirname(self.root)))

    def test_the_buttons_are_in_the_order_of_the_choices(self):
        self.assertEqual(list(config.CHOICES), [choice for choice, _label in config.role_labels()])


class VisibilityTests(ProjectCase):
    """Showing and ignoring touch the ignored folders and nothing else: the role a folder has stays."""

    def visibility(self, relative, shown, **props):
        return config.apply_visibility(self.workspace(**props), {**DEFAULT_PROPS, **props}, self.path(relative), shown)

    def test_ignoring_adds_the_path_and_leaves_the_rules_alone(self):
        change = self.visibility("web", False, ogmkdev_folder_rules="web=assets")
        self.assertEqual({"ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES) + ",web"}, change.values)

    def test_showing_what_was_ignored_keeps_its_rule(self):
        props = {"ogmkdev_folder_rules": "web=assets", "ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES) + ",web"}
        workspace = self.workspace(**props)
        self.assertIsNone(workspace.role(self.path("web")), "ignored: no role")
        change = self.visibility("web", True, **props)
        self.assertEqual({"ogmkdev_exclude": ",".join(DEFAULT_EXCLUDES)}, change.values)
        self.assertEqual("assets", self.workspace(**{**props, **change.values}).role(self.path("web")))

    def test_the_project_folder_and_outside_paths_change_nothing(self):
        self.assertEqual(config.Change({}, ()), self.visibility(".", False))
        workspace = self.workspace()
        self.assertEqual(config.Change({}, ()),
                         config.apply_visibility(workspace, DEFAULT_PROPS, os.path.dirname(self.root), False))

    def test_a_choice_for_a_shown_folder_changes_what_the_visibility_would_not(self):
        props = {"ogmkdev_folder_rules": "web=assets"}
        self.assertEqual({}, self.visibility("web", True, **props).values)
        self.assertEqual({"ogmkdev_folder_rules": "web=build"},
                         config.apply_choice(self.workspace(**props), {**DEFAULT_PROPS, **props}, self.path("web"), "build").values)


class RoundTripTests(ProjectCase):
    """What a choice writes is what the workspace reads back from the .editorconfig, with the case of the folder names."""

    def test_the_case_of_a_folder_name_survives_the_editorconfig(self):
        from ogmkdev.settings import SettingsStore
        os.makedirs(self.path("Resources/Img"))
        store = SettingsStore(self.root, global_path=os.path.join(self.root, "global", ".editorconfig"))
        change = config.apply_choice(self.workspace(), DEFAULT_PROPS, self.path("Resources"), "build")
        store.apply("project", change.values)
        with open(os.path.join(self.root, ".editorconfig"), encoding="utf-8") as handle:
            self.assertIn("ogmkdev_folder_rules = Resources=build", handle.read())
        workspace = Workspace.from_properties([self.root], store.effective_for(self.path("_")))
        self.assertEqual("build", workspace.role(self.path("Resources")))
        self.assertEqual("build", workspace.role(self.path("Resources/Img")))


class DecisionTests(ProjectCase):
    def test_role_is_the_first_part_of_decide_for_every_path(self):
        workspace = self.workspace(ogmkdev_folder_rules="web=assets; tests=none; src/app=build")
        seen = 0
        for directory, folders, files in os.walk(self.root):
            for name in folders + files:
                path = os.path.join(directory, name)
                self.assertEqual(workspace.role(path), workspace.decide(path)[0], path)
                seen += 1
        self.assertGreater(seen, 10)

    def test_the_rule_of_a_folder_above_names_that_folder(self):
        workspace = self.workspace(ogmkdev_folder_rules="tests=none")
        role, reason = workspace.decide(self.path("tests/unit"))
        self.assertIsNone(role)
        self.assertEqual("rule 'tests=none', which applies to everything below tests", reason)
        self.assertEqual((None, "rule 'tests=none'"), workspace.decide(self.path("tests")))

    def test_a_name_in_the_path_gives_the_role_and_says_so(self):
        workspace = self.workspace()
        self.assertEqual(("test", "its name 'tests' makes it a test folder"), workspace.decide(self.path("tests")))
        self.assertEqual(("test", "'tests' in its path makes it a test folder"), workspace.decide(self.path("tests/unit")))

    def test_the_buttons_are_the_roles_of_the_workspace(self):
        self.assertEqual(set(ROLES), set(config.ROLE_ORDER))

    def test_the_entries_that_hide_a_path_are_in_the_order_of_the_list(self):
        workspace = self.workspace(ogmkdev_exclude="web,*.css,web/css")
        self.assertEqual(("web", "*.css", "web/css"), workspace.excluded_by(self.path("web/css/site.css")))


if __name__ == "__main__":
    unittest.main()
