"""The pages of the languages in the Preferences: a page for each language the program supports, and what is set on a page.

What a page sets is written to the section of the EditorConfig file that matches the files of the language (``[*.{py,pyw,pyi}]``),
so the tests go from the table of the pages (ogmkdev.langpages), by the schema and the store (ogmkdev.settings), to what the
program reads for a file: its version, its indentation, its code templates.
"""

import os
import tempfile
import unittest

from ogmkdev import editorconfig, langpages, languages, templates
from ogmkdev import settings as S
from ogmkdev.manage.settings import Settings
from ogmkdev.outcome import Failure


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class PageTableTests(unittest.TestCase):
    def test_every_language_of_the_registry_has_a_page(self):
        pages = {page.language for page in langpages.PAGES if page.language and not page.layer}
        for language in languages.LANGUAGES:
            if language == "pypy":  # no file name tells it: its files are named by their first line or by a section
                continue
            self.assertIn(language, pages | {page.key for page in langpages.PAGES}, language)

    def test_the_languages_the_editor_colours_have_a_page(self):
        names = {page.name for page in langpages.PAGES}
        for wanted in ("PHP", "Python", "Go", "SQL", "MySQL", "MSSQL", "MariaDB", "PostgreSQL", "Oracle", "Apache Hive",
                       "ECMAScript", "TypeScript", "Rust", "Ruby", "Lua", "YAML", "Markdown", "BareDown", "Mustache", "Twig"):
            self.assertIn(wanted, names)

    def test_a_page_speaks_for_the_files_the_program_detects_as_its_language(self):
        for page in langpages.PAGES:
            if page.layer or page.parent or page.language not in languages.LANGUAGES or page.key not in languages.LANGUAGES:
                continue
            pattern = editorconfig.compile_section_glob(page.glob)
            for extension in page.extensions:
                name = f"example.{extension}"
                self.assertTrue(pattern.match(name), f"{page.glob} does not match {name}")
                self.assertEqual(page.language, languages.detect(name).language, name)

    def test_a_page_of_a_sql_dialect_speaks_for_the_files_that_name_it(self):
        for page in langpages.PAGES:
            if page.parent != "sql":
                continue
            name = f"schema.{page.dialect}.sql"
            self.assertTrue(editorconfig.compile_section_glob(page.glob).match(name), name)
            detection = languages.detect(name)
            self.assertEqual(("sql", page.dialect), (detection.language, detection.dialect), name)
            self.assertFalse(editorconfig.compile_section_glob(page.glob).match("schema.sql"))

    def test_the_versions_of_a_page_are_those_of_its_language(self):
        for page in langpages.PAGES:
            if page.versions:
                known = languages.LANGUAGES[page.key]
                self.assertEqual(tuple(known.dialects), page.versions, page.key)
                self.assertEqual(known.default_dialect, page.default_version, page.key)
        self.assertEqual({"php", "python", "ecmascript", "sql"}, {page.key for page in langpages.PAGES if page.versions})

    def test_the_path_of_a_page_goes_through_the_pages_above_it(self):
        mysql = langpages.PAGES_BY_KEY["sql_mysql"]
        self.assertEqual(("Languages", "SQL", "MySQL"), langpages.path_of(mysql))
        self.assertEqual("Languages / SQL / MySQL", langpages.group_of(mysql))
        self.assertEqual(("Languages", "Go"), langpages.path_of(langpages.PAGES_BY_KEY["go"]))

    def test_the_keys_of_the_pages_are_unique(self):
        keys = [page.key for page in langpages.PAGES]
        self.assertEqual(len(keys), len(set(keys)))

    def test_a_template_layer_speaks_for_its_compound_extension(self):
        mustache = langpages.PAGES_BY_KEY["mustache"]
        self.assertEqual("*.mustache.*", mustache.glob)
        self.assertTrue(editorconfig.compile_section_glob(mustache.glob).match("page.mustache.html"))
        self.assertFalse(editorconfig.compile_section_glob(mustache.glob).match("page.html"))


class SchemaTests(unittest.TestCase):
    def test_every_setting_of_a_page_stands_in_the_category_of_the_page(self):
        for setting in S.SCHEMA:
            if not setting.of:
                continue
            page = langpages.PAGES_BY_KEY[setting.of]
            self.assertEqual(langpages.group_of(page), setting.group, setting.key)
            self.assertEqual(page.glob, setting.section, setting.key)

    def test_the_keys_are_unique_and_fit_the_options_of_the_facade(self):
        keys = [setting.key for setting in S.SCHEMA]
        self.assertEqual(len(keys), len(set(keys)))
        for key in keys:
            self.assertRegex(key, r"^[a-z][a-z0-9_]*$")

    def test_a_language_page_has_its_indentation_and_its_templates(self):
        for page in langpages.PAGES:
            keys = [setting.key for setting in S.SCHEMA if setting.of == page.key]
            self.assertIn(S.language_key(page, "indent_style"), keys, page.key)
            self.assertIn(S.language_key(page, "indent_size"), keys, page.key)
            self.assertIn(S.language_key(page, "templates"), keys, page.key)

    def test_the_built_in_templates_are_listed_where_a_language_has_some(self):
        for page in langpages.PAGES:
            listed = S.language_key(page, "templates_off") in S.SETTINGS_BY_KEY
            has = bool(page.language and templates.builtin_for(page.language, page.dialect, page.layer))
            self.assertEqual(has, listed, page.key)
        self.assertIn("lang_php_templates_off", S.SETTINGS_BY_KEY)
        self.assertNotIn("lang_go_templates_off", S.SETTINGS_BY_KEY)

    def test_php_keeps_the_key_of_its_version(self):
        setting = S.SETTINGS_BY_KEY["ogmkdev_dialect"]
        self.assertEqual("php", setting.of)
        self.assertEqual("ogmkdev_dialect", setting.name)
        self.assertEqual(("*.php",), setting.also)

    def test_the_other_versions_are_the_same_property_in_another_section(self):
        python = S.SETTINGS_BY_KEY["lang_python_version"]
        self.assertEqual("ogmkdev_dialect", python.name)
        self.assertEqual("*.{py,pyw,pyi}", python.section)
        self.assertEqual(("2", "3"), python.choices)
        sql = S.SETTINGS_BY_KEY["lang_sql_version"]
        self.assertIn("mssql", sql.choices)
        self.assertEqual("generic", sql.default)

    def test_the_tree_has_a_page_for_each_language_and_the_dialects_of_sql_below_sql(self):
        tree = S.category_tree()
        languages_node = next(node for node in tree if node["name"] == "Languages")
        names = [child["name"] for child in languages_node["children"]]
        for wanted in ("PHP", "Python", "Go", "SQL", "ECMAScript", "Markup"):
            self.assertIn(wanted, names)
        sql = next(child for child in languages_node["children"] if child["name"] == "SQL")
        self.assertEqual(["MySQL", "MariaDB", "MSSQL", "PostgreSQL", "Oracle", "Apache Hive"],
                         [child["name"] for child in sql["children"]])
        self.assertEqual("Languages / SQL / MSSQL", sql["children"][2]["path"])

    def test_the_search_finds_the_templates_and_the_pages(self):
        self.assertIn("lang_php_templates", [setting.key for setting in S.search("template")])
        self.assertIn("ogmkdev_templates", [setting.key for setting in S.search("templates")])
        found = [setting.key for setting in S.search("mssql")]
        self.assertIn("lang_sql_mssql_indent_size", found)
        self.assertIn("lang_sql_version", found, "the choices of a setting are searched too")
        self.assertEqual(["lang_python_indent_size"], [s.key for s in S.search("python indent size")])
        self.assertIn("lang_go_indent_style", [setting.key for setting in S.search("go indent")])

    def test_the_choices_are_worded(self):
        self.assertEqual("MySQL", S.choice_label("mysql"))
        self.assertEqual("ES2022", S.choice_label("es2022"))
        self.assertEqual("Apache Hive", S.choice_label("apache-hive"))
        self.assertEqual("Inherit", S.choice_label(S.INHERIT))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.project = os.path.join(self.root, "project")
        os.makedirs(self.project)
        self.store = S.SettingsStore(self.project, global_path=os.path.join(self.root, "global", ".editorconfig"))

    def tearDown(self):
        self._tmp.cleanup()

    def effective(self, name, scope_path=None):
        return self.store.effective_for(os.path.join(self.project, name))

    def test_the_indent_size_of_a_language_is_written_to_the_section_of_its_files(self):
        self.store.apply("project", {"lang_python_indent_size": "2"})
        text = read(self.store.path_for("project"))
        self.assertIn("[*.{py,pyw,pyi}]\nindent_size = 2", text)
        self.assertEqual("2", self.effective("a.py")["indent_size"])
        self.assertEqual("2", self.effective("b.pyi")["indent_size"])
        self.assertNotIn("indent_size", self.effective("a.js"))

    def test_the_value_of_a_language_is_read_from_its_own_section_only(self):
        self.store.apply("project", {"indent_size": "8", "lang_python_indent_size": "2", "lang_go_indent_size": "3"})
        values = self.store.read("project")
        self.assertEqual("8", values["indent_size"])
        self.assertEqual("2", values["lang_python_indent_size"])
        self.assertEqual("3", values["lang_go_indent_size"])
        self.assertNotIn("lang_rust_indent_size", values)

    def test_a_section_of_another_name_is_not_the_page_and_not_the_general_setting(self):
        editorconfig.write_property(self.store.path_for("project"), "*.py", "indent_size", "2")
        self.assertEqual({}, self.store.read("project"), "[*.py] is no section of the Python page, and no [*] either")
        self.assertEqual("2", self.effective("a.py")["indent_size"], "it still applies to the files, as every EditorConfig file does")

    def test_the_default_removes_the_key_and_the_file_inherits_again(self):
        self.store.apply("project", {"indent_size": "8", "lang_python_indent_size": "2"})
        self.store.apply("project", {"lang_python_indent_size": "0"})
        self.assertNotIn("lang_python_indent_size", self.store.read("project"))
        self.assertEqual("8", self.effective("a.py")["indent_size"])
        self.store.apply("project", {"lang_python_indent_style": "tab"})
        self.store.apply("project", {"lang_python_indent_style": S.INHERIT})
        self.assertNotIn("indent_style", self.effective("a.py"))

    def test_a_section_written_later_does_not_overrule_the_narrower_one(self):
        self.store.apply("project", {"lang_python_indent_size": "2"})
        self.store.apply("project", {"indent_size": "8"})  # [*] comes after [*.py] in the order of the writing...
        text = read(self.store.path_for("project"))
        self.assertLess(text.index("[*]"), text.index("[*.{py,pyw,pyi}]"), "...and in front of it in the file")
        self.assertEqual("2", self.effective("a.py")["indent_size"])
        self.assertEqual("8", self.effective("a.js")["indent_size"])

    def test_a_sql_dialect_stands_behind_the_sql_files_it_is_one_of(self):
        self.store.apply("project", {"lang_sql_mysql_indent_style": "tab"})
        self.store.apply("project", {"lang_sql_indent_style": "space"})
        self.assertEqual("tab", self.effective("schema.mysql.sql")["indent_style"])
        self.assertEqual("space", self.effective("schema.sql")["indent_style"])
        self.assertEqual("space", self.effective("schema.mssql.sql")["indent_style"])

    def test_the_version_of_the_language_chooses_its_dialect_for_the_detection(self):
        self.store.apply("project", {"lang_python_version": "2", "lang_sql_version": "mssql", "ogmkdev_dialect": "8.3"})
        python = languages.detect("a.py", editorconfig.settings_from_properties(self.effective("a.py")).custom)
        self.assertEqual(("python", "2"), (python.language, python.dialect))
        sql = languages.detect("q.sql", editorconfig.settings_from_properties(self.effective("q.sql")).custom)
        self.assertEqual(("sql", "mssql"), (sql.language, sql.dialect))
        php = languages.detect("a.phtml", editorconfig.settings_from_properties(self.effective("a.phtml")).custom)
        self.assertEqual(("php", "8.3"), (php.language, php.dialect))
        js = languages.detect("a.js", editorconfig.settings_from_properties(self.effective("a.js")).custom)
        self.assertEqual(("ecmascript", "es2022"), (js.language, js.dialect))

    def test_a_version_that_an_earlier_program_wrote_to_the_php_section_is_still_read_and_replaced(self):
        path = self.store.path_for("project")
        editorconfig.write_property(path, "*.php", "ogmkdev_dialect", "8.1")
        self.assertEqual("8.1", self.store.read("project")["ogmkdev_dialect"])
        self.store.apply("project", {"ogmkdev_dialect": "8.4"})
        self.assertEqual("8.4", self.store.read("project")["ogmkdev_dialect"])
        self.assertEqual("8.4", self.effective("a.php")["ogmkdev_dialect"])
        self.assertNotIn("[*.php]\nogmkdev_dialect", read(path), "the old section no longer holds a value that would overrule")
        self.store.apply("project", {"ogmkdev_dialect": "8.6"})  # the default
        self.assertNotIn("ogmkdev_dialect", self.effective("a.php"))

    def test_the_global_file_applies_its_sections_to_the_files_they_match(self):
        self.store.apply("global", {"lang_python_indent_size": "3", "indent_style": "tab"})
        self.assertEqual("3", self.effective("a.py")["indent_size"])
        self.assertNotIn("indent_size", self.effective("a.js"))
        self.assertEqual("tab", self.effective("a.js")["indent_style"])
        self.store.apply("project", {"lang_python_indent_size": "5"})
        self.assertEqual("5", self.effective("a.py")["indent_size"], "the project's file beats the global one")

    def test_the_global_version_of_php_reaches_php_files(self):
        self.store.apply("global", {"ogmkdev_dialect": "7.4"})
        self.assertEqual("7.4", self.effective("a.php")["ogmkdev_dialect"])

    def test_a_setting_is_the_value_its_property_has_for_a_file_of_its_section(self):
        self.store.apply("project", {"lang_go_indent_style": "tab"})
        self.assertEqual("tab", self.store.value("lang_go_indent_style", os.path.join(self.project, "main.go")))
        self.assertEqual(S.INHERIT, self.store.value("lang_go_indent_style", os.path.join(self.project, "main.py")))


class TemplateStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._tmp.name, "project")
        os.makedirs(self.project)
        self.store = S.SettingsStore(self.project, global_path=os.path.join(self._tmp.name, "global", ".editorconfig"))

    def tearDown(self):
        self._tmp.cleanup()

    def registry(self, name):
        path = os.path.join(self.project, name)
        settings = editorconfig.settings_from_properties(self.store.effective_for(path))
        detection = languages.detect(path, settings.custom)
        return templates.registry_for(detection.language, detection.dialect, settings.custom, detection.template)

    def test_the_templates_of_a_page_are_properties_of_its_section_one_for_each(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint(${value:x})$0\ndbg\tbreakpoint()\\n$0"})
        text = read(self.store.path_for("project"))
        self.assertIn("[*.{py,pyw,pyi}]", text)
        self.assertIn("ogmkdev_template_pr = print(${value:x})$0", text)
        self.assertIn("ogmkdev_template_dbg = breakpoint()\\n$0", text)

    def test_the_templates_are_read_back_as_rows_and_work_in_the_editor(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint(${value:x})$0\ndbg\tbreakpoint()\\n$0"})
        self.assertEqual("pr\tprint(${value:x})$0\ndbg\tbreakpoint()\\n$0", self.store.read("project")["lang_python_templates"])
        found = {t.trigger: t for t in self.registry("a.py").complete("")}
        self.assertEqual("print(x)", templates.expand(found["pr"]).text)
        self.assertEqual("breakpoint()\n", templates.expand(found["dbg"]).text)

    def test_a_template_of_one_language_is_not_offered_in_another(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)"})
        self.assertIn("pr", [t.trigger for t in self.registry("a.py").complete("")])
        self.assertNotIn("pr", [t.trigger for t in self.registry("a.js").complete("")])
        self.assertNotIn("pr", [t.trigger for t in self.registry("a.txt").complete("")])

    def test_the_templates_of_every_language_are_in_the_general_section(self):
        self.store.apply("project", {"ogmkdev_templates": "todo\tTODO: $0"})
        self.assertIn("[*]\nogmkdev_template_todo = TODO: $0", read(self.store.path_for("project")))
        for name in ("a.py", "a.js", "q.sql", "notes.txt"):
            self.assertIn("todo", [t.trigger for t in self.registry(name).complete("")], name)

    def test_a_template_that_is_gone_from_the_rows_is_removed_from_the_file(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)\ndbg\tbreakpoint()"})
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)"})
        text = read(self.store.path_for("project"))
        self.assertIn("ogmkdev_template_pr", text)
        self.assertNotIn("ogmkdev_template_dbg", text)
        self.store.apply("project", {"lang_python_templates": ""})
        self.assertNotIn("ogmkdev_template_", read(self.store.path_for("project")))
        self.assertNotIn("lang_python_templates", self.store.read("project"))

    def test_the_templates_of_other_sections_are_left_alone(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)", "lang_go_templates": "pf\tfmt.Println($0)"})
        self.store.apply("project", {"lang_python_templates": ""})
        self.assertEqual({"lang_go_templates": "pf\tfmt.Println($0)"}, self.store.read("project"))

    def test_a_row_without_a_body_or_with_a_wrong_trigger_is_not_written(self):
        self.store.apply("project", {"lang_python_templates": "empty\t\nBad\tx\nok\ty"})
        self.assertEqual({"lang_python_templates": "ok\ty"}, self.store.read("project"))

    def test_a_built_in_template_that_is_switched_off_is_not_offered(self):
        self.assertIn("fn", [t.trigger for t in self.registry("a.php").complete("")])
        self.store.apply("project", {"lang_php_templates_off": "fn,heredoc"})
        self.assertIn("ogmkdev_templates_off = fn,heredoc", read(self.store.path_for("project")))
        offered = [t.trigger for t in self.registry("a.php").complete("")]
        self.assertNotIn("fn", offered)
        self.assertNotIn("heredoc", offered)
        self.assertIn("foreach", offered)
        self.assertIn("fn", [t.trigger for t in self.registry("a.js").complete("")] + ["fn"], "only the files of the page")
        self.assertNotIn("heredoc", [t.trigger for t in self.registry("a.phtml").complete("")])

    def test_a_template_of_your_own_replaces_a_switched_off_one_of_the_same_trigger(self):
        self.store.apply("project", {"lang_php_templates_off": "fn", "lang_php_templates": "fn\tfn() => $0"})
        found = [t for t in self.registry("a.php").complete("fn") if t.trigger == "fn"]
        self.assertEqual(["fn() => "], [templates.expand(t).text for t in found])

    def test_a_page_of_a_sql_dialect_switches_off_what_its_files_are_offered(self):
        self.store.apply("project", {"lang_sql_mysql_templates_off": "createtable"})
        self.assertNotIn("createtable", [t.trigger for t in self.registry("schema.mysql.sql").complete("")])
        self.assertIn("createtable", [t.trigger for t in self.registry("schema.sql").complete("")])
        self.assertIn("createtable", [t.trigger for t in self.registry("schema.mssql.sql").complete("")])

    def test_the_text_of_templates_is_checked_when_it_is_typed(self):
        setting = S.SETTINGS_BY_KEY["lang_python_templates"]
        self.assertIsInstance(S.parse_value(setting, "Bad\tx"), Failure)
        self.assertIsInstance(S.parse_value(setting, "a b\tx"), Failure)
        self.assertIsInstance(S.parse_value(setting, "pr\tx\npr\ty"), Failure)
        self.assertEqual(["pr\tx", "dbg\ty"], S.parse_value(setting, "pr\tx\n\ndbg\ty\n"))
        self.assertEqual([], S.parse_value(setting, ""))
        self.assertEqual("pr\tx\ndbg\ty", S.text_of_rows(setting, ["pr\tx", "", "dbg\ty"]))

    def test_the_builtin_list_is_one_name_a_comma_apart(self):
        setting = S.SETTINGS_BY_KEY["lang_php_templates_off"]
        self.assertEqual(["fn", "heredoc"], S.rows_of(setting, "fn, heredoc"))
        self.assertEqual("fn,heredoc", S.text_of_rows(setting, ["fn", "heredoc"]))


class FacadeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._tmp.name, "project")
        os.makedirs(self.project)
        self.settings = Settings(self.project, os.path.join(self._tmp.name, "global", ".editorconfig"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_settings_of_the_pages_are_options(self):
        for page in langpages.PAGES:
            self.assertIn(S.language_key(page, "indent_size"), self.settings.options)

    def test_an_option_of_a_page_has_the_value_of_its_section(self):
        python = os.path.join(self.project, "a.py")
        other = os.path.join(self.project, "a.js")
        self.assertIsNone(self.settings.put("project", "lang_python_indent_size", "2"))
        self.assertEqual(2, self.settings.value("lang_python_indent_size", python))
        self.assertEqual("project", self.settings.source("lang_python_indent_size"))
        self.assertEqual("file", self.settings.source("lang_python_indent_size", python), "the settings of a file include its project's")
        self.assertEqual(0, self.settings.value("lang_python_indent_size", other))
        self.assertEqual("default", self.settings.source("lang_python_indent_size", other))
        self.assertEqual(2, self.settings.value("indent_size", python), "what applies to a Python file is what its page says")
        self.assertEqual(4, self.settings.value("indent_size", other))

    def test_a_text_of_templates_is_refused_by_the_option_only_as_a_text(self):
        self.assertIsNone(self.settings.put("project", "lang_python_templates", "pr\tprint($0)"))
        self.assertEqual(["pr\tprint($0)"], self.settings.value("lang_python_templates"))


if __name__ == "__main__":
    unittest.main()
