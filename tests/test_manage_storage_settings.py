"""The storage facade (documents and namespaces in two scopes, the projects file) and the settings facade (typed options over
the EditorConfig files, extensions add their own)."""

import os
import tempfile
import unittest

from ogmkdev import settings as program_settings
from ogmkdev.kit import Failure
from ogmkdev.manage.settings import Settings, option_of
from ogmkdev.manage.storage import PROJECT_FOLDER, Storage


class IsolatedConfig(unittest.TestCase):
    """Every test has its own config folder: the projects file and the global settings never touch the user's."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.folder = self._directory.name
        self._previous = os.environ.get("XDG_CONFIG_HOME")
        self.config = os.path.join(self.folder, "config")
        os.environ["XDG_CONFIG_HOME"] = self.config
        self.project = os.path.join(self.folder, "project")
        os.makedirs(self.project)

    def tearDown(self):
        if self._previous is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._previous
        self._directory.cleanup()


class StorageTests(IsolatedConfig):
    def setUp(self):
        super().setUp()
        self.storage = Storage(self.project, os.path.join(self.config, "ogmkdev"))

    def test_a_namespace_keeps_values_in_the_project_folder(self):
        space = self.storage.namespace("metrics")
        self.assertIsNone(space.get("runs"))
        space.set("runs", 3)
        self.assertEqual(3, self.storage.namespace("metrics").get("runs"))
        self.assertTrue(os.path.isfile(os.path.join(self.project, PROJECT_FOLDER, "metrics.json")))

    def test_the_global_scope_is_the_users_config_folder(self):
        self.storage.namespace("colours", "global").set("accent", "#ff0000")
        self.assertTrue(os.path.isfile(os.path.join(self.config, "ogmkdev", "colours.json")))
        self.assertEqual("#ff0000", self.storage.namespace("colours", "global").get("accent"))
        self.assertIsNone(self.storage.namespace("colours", "project").get("accent"))

    def test_a_scope_that_does_not_exist_is_a_failure(self):
        self.assertIsInstance(self.storage.namespace("x", "universe"), Failure)

    def test_a_namespace_name_cannot_leave_the_folder(self):
        self.assertIsInstance(self.storage.namespace("../../etc/passwd"), Failure)

    def test_another_project_has_its_own_documents(self):
        other = os.path.join(self.folder, "other")
        os.makedirs(other)
        self.storage.namespace("n").set("k", "first")
        self.storage.use_project(other)
        self.assertIsNone(self.storage.namespace("n").get("k"))
        self.storage.use_project(self.project)
        self.assertEqual("first", self.storage.namespace("n").get("k"))

    def test_the_projects_file_remembers_projects_and_attached_folders(self):
        lib = os.path.join(self.folder, "lib")
        os.makedirs(lib)
        self.assertEqual([], self.storage.attached())
        self.assertIsInstance(self.storage.remember([lib]), str)
        self.assertEqual([lib], self.storage.attached())
        self.assertEqual(self.project, self.storage.recent(5)[0].folder)

    def test_projects_are_linked_and_unlinked(self):
        other = os.path.join(self.folder, "other")
        os.makedirs(other)
        self.storage.remember([])
        self.assertIsInstance(self.storage.link(other), str)
        self.assertEqual([other], self.storage.linked())
        self.storage.unlink(other)
        self.assertEqual([], self.storage.linked())

    def test_the_overview_names_both_places(self):
        self.storage.namespace("n").set("k", 1)
        text = "\n".join(self.storage.describe())
        self.assertIn(os.path.join(self.config, "ogmkdev"), text)
        self.assertIn(PROJECT_FOLDER, text)
        self.assertIn("project documents: n", text)

    def test_the_project_folder_is_hidden_so_it_is_not_in_the_tree_and_not_indexed(self):
        from ogmkdev.workspace import Workspace
        os.makedirs(os.path.join(self.project, PROJECT_FOLDER))
        self.storage.namespace("n").set("k", 1)
        workspace = Workspace(folders=[self.project])
        self.assertTrue(workspace.is_hidden(os.path.join(self.project, PROJECT_FOLDER)))
        self.assertTrue(workspace.is_hidden(os.path.join(self.project, PROJECT_FOLDER, "n.json")))


class SettingsTests(IsolatedConfig):
    def setUp(self):
        super().setUp()
        self.global_path = os.path.join(self.config, "ogmkdev", ".editorconfig")
        self.settings = Settings(self.project, self.global_path)

    def test_every_setting_of_the_schema_is_an_option(self):
        self.assertEqual({setting.key for setting in program_settings.SCHEMA},
                         {option.key for option in self.settings.options.all()})

    def test_no_setting_falls_back_to_text_by_accident(self):
        # a setting whose default does not fit its kind would turn into a text option: all of them fit
        for setting in program_settings.SCHEMA:
            if setting.kind in ("choice", "int", "bool", "color"):
                self.assertNotEqual("text", option_of(setting).kind, setting.key)

    def test_a_list_of_the_schema_is_a_list_option_with_its_separator_and_the_ui_that_shows_it(self):
        options = self.settings.options
        names, rules, attached = (options.get(key) for key in (
            "ogmkdev_test_roots", "ogmkdev_folder_rules", program_settings.ATTACHED_KEY))
        self.assertEqual(("list", ",", "rows"), (names.kind, names.separator, names.ui))
        self.assertEqual(("list", ";", "rules"), (rules.kind, rules.separator, rules.ui))
        self.assertEqual(("list", "folders"), (attached.kind, attached.ui))
        self.assertEqual("switch", options.get("ogmkdev_cursor_blink").ui)
        self.assertEqual("segmented", options.get("ogmkdev_cursor_style").ui)
        self.assertEqual("spin", options.get("indent_size").ui)

    def test_a_list_is_put_as_its_text_and_read_as_its_rows(self):
        self.assertEqual(["tests", "test", "spec"], self.settings.value("ogmkdev_test_roots"))
        self.assertIsNone(self.settings.put("project", "ogmkdev_test_roots", "e2e,unit"))
        self.assertEqual(["e2e", "unit"], self.settings.value("ogmkdev_test_roots"))
        self.assertEqual("e2e,unit", self.settings.text("ogmkdev_test_roots"))
        self.assertIsNone(self.settings.put("project", "ogmkdev_exclude", ""))
        self.assertEqual([], self.settings.value("ogmkdev_exclude"), "a list that holds nothing is a value too")
        self.assertIsNone(self.settings.put("project", "ogmkdev_folder_rules", "web=assets; docs=none"))
        self.assertEqual(["web=assets", "docs=none"], self.settings.value("ogmkdev_folder_rules"))

    def test_an_extension_names_the_ui_of_its_option(self):
        self.assertNotIsInstance(self.settings.option("myext_level", "Level", "int", "3", group="My extension", ui="dial"),
                                 Failure)
        self.assertNotIsInstance(self.settings.option("myext_names", "Names", "list", "a,b", group="My extension"), Failure)
        self.assertEqual("dial", self.settings.options.get("myext_level").ui)
        extra = {setting.key: setting for setting in self.settings.schema()}
        self.assertEqual("dial", program_settings.ui_of(extra["myext_level"]))
        self.assertEqual("rows", program_settings.ui_of(extra["myext_names"]), "none named: the one of the kind")
        self.assertEqual(["a", "b"], self.settings.value("myext_names"))

    def test_a_value_is_typed(self):
        self.assertIsInstance(self.settings.value("indent_size"), int)
        self.assertIsInstance(self.settings.value("insert_final_newline"), bool)
        self.assertEqual("default", self.settings.source("indent_size"))

    def test_a_put_writes_the_file_of_the_scope_and_the_value_follows(self):
        self.assertIsNone(self.settings.put("project", "indent_size", "2"))
        self.assertEqual(2, self.settings.value("indent_size"))
        self.assertEqual("project", self.settings.source("indent_size"))
        with open(os.path.join(self.project, ".editorconfig"), encoding="utf-8") as handle:
            self.assertIn("indent_size", handle.read())

    def test_the_project_wins_over_the_global_scope(self):
        self.settings.put("global", "indent_size", "8")
        self.assertEqual(("global", 8), (self.settings.source("indent_size"), self.settings.value("indent_size")))
        self.settings.put("project", "indent_size", "3")
        self.assertEqual(("project", 3), (self.settings.source("indent_size"), self.settings.value("indent_size")))

    def test_a_text_that_does_not_fit_the_option_is_refused_and_writes_nothing(self):
        answer = self.settings.put("project", "indent_size", "wide")
        self.assertIsInstance(answer, Failure)
        self.assertFalse(os.path.exists(os.path.join(self.project, ".editorconfig")))

    def test_an_unknown_key_or_scope_is_refused(self):
        self.assertIsInstance(self.settings.put("project", "no_such_option", "1"), Failure)
        self.assertIsInstance(self.settings.put("universe", "indent_size", "1"), Failure)

    def test_an_extension_adds_an_option_that_the_dialog_shows_and_the_files_keep(self):
        added = self.settings.option("myext_level", "Level", "choice", "low", ("low", "high"), "My extension")
        self.assertNotIsInstance(added, Failure)
        self.assertIn("myext_level", [setting.key for setting in self.settings.schema()])
        self.assertEqual("low", self.settings.value("myext_level"))
        self.assertIsNone(self.settings.put("project", "myext_level", "high"))
        self.assertEqual("high", self.settings.value("myext_level"))
        self.assertIsInstance(self.settings.put("project", "myext_level", "medium"), Failure)
        # a second settings object over the same files reads it back (the option is registered again there)
        again = Settings(self.project, self.global_path)
        again.option("myext_level", "Level", "choice", "low", ("low", "high"), "My extension")
        self.assertEqual("high", again.value("myext_level"))

    def test_an_option_is_added_once(self):
        self.settings.option("myext_flag", "Flag", "bool", "false")
        self.assertIsInstance(self.settings.option("myext_flag", "Flag", "bool", "false"), Failure)
        self.assertIsInstance(self.settings.option("indent_size", "Again", "int", "4"), Failure)

    def test_a_value_for_a_file_comes_from_the_editorconfig_sections(self):
        with open(os.path.join(self.project, ".editorconfig"), "w", encoding="utf-8") as handle:
            handle.write("root = true\n\n[*.py]\nindent_size = 4\n\n[*.js]\nindent_size = 2\n")
        self.assertEqual(4, self.settings.value("indent_size", os.path.join(self.project, "a.py")))
        self.assertEqual(2, self.settings.value("indent_size", os.path.join(self.project, "a.js")))
        self.assertEqual("file", self.settings.source("indent_size", os.path.join(self.project, "a.js")))

    def test_another_project_has_its_own_values(self):
        other = os.path.join(self.folder, "other")
        os.makedirs(other)
        self.settings.put("project", "indent_size", "3")
        self.settings.use_project(other)
        self.assertEqual("default", self.settings.source("indent_size"))
        self.settings.use_project(self.project)
        self.assertEqual(3, self.settings.value("indent_size"))

    def test_the_overview_counts_the_options_and_names_the_files(self):
        self.settings.option("myext_flag", "Flag", "bool", "false")
        text = "\n".join(self.settings.describe())
        self.assertIn(f"{len(program_settings.SCHEMA) + 1} option(s)", text)
        self.assertIn("1 from extensions", text)
        self.assertIn("myext_flag", text)


if __name__ == "__main__":
    unittest.main()
