"""The pages of the languages in the settings dialog: a page for each language, each with its version (where it has one), its
indentation and its code templates; the built-in templates as switches, and your own as rows of a trigger and a body. What is set
is written to the section of the language's files in the EditorConfig file, and the dialog shows it again when it is opened.

These tests use a project folder and a global file in a temporary folder, never the user's own settings.
"""

import os
import tempfile
import unittest

from ogmkdev import langpages, templates
from ogmkdev.settings import INHERIT, SETTINGS_BY_KEY, SettingsStore
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, pump_until

if GTK_AVAILABLE:
    from gi.repository import Gtk

    from ogmkdev.frame.setting_controls import ListEditor, Segmented, SwitchList
    from ogmkdev.frame.settings_dialog import SettingsDialog


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class LanguagePageTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._directory.name, "project")
        os.makedirs(self.project)
        self.store = SettingsStore(self.project, global_path=os.path.join(self._directory.name, "global", ".editorconfig"))
        self.parent = Gtk.Window()
        self.addCleanup(self.parent.destroy)
        self.saved = []

    def tearDown(self):
        self._directory.cleanup()

    def open_dialog(self, scope="project", select=""):
        dialog = SettingsDialog(self.parent, self.store, scope, select, self.saved.append)
        self.addCleanup(dialog.destroy)
        return dialog

    def editorconfig(self, scope="project"):
        with open(self.store.path_for(scope), encoding="utf-8") as handle:
            return handle.read()

    @staticmethod
    def template_row(editor, trigger, body):
        """Adds a row to the editor of templates and types the trigger and the body into it."""
        row = editor.add()
        entry, scroll = row.parts.widgets
        entry.set_text(trigger)
        scroll.get_child().get_buffer().set_text(body)
        return row

    # ------------------------------------------------------------------------------------------ the tree

    def test_the_tree_has_a_page_for_each_language_and_the_dialects_of_sql_below_sql(self):
        dialog = self.open_dialog()
        paths = []
        dialog.tree_store.foreach(lambda model, _path, iterator: paths.append(model[iterator][1]) or False)
        for page in langpages.PAGES:
            self.assertIn(langpages.group_of(page), paths, page.key)
        for wanted in ("Languages / PHP", "Languages / Python", "Languages / Go", "Languages / SQL",
                       "Languages / SQL / MySQL", "Languages / SQL / MSSQL"):
            self.assertIn(wanted, paths)

    def test_a_page_shows_the_version_the_indentation_and_the_templates_of_its_language(self):
        dialog = self.open_dialog(select="Languages / Python")
        self.assertEqual(["lang_python_version", "lang_python_indent_style", "lang_python_indent_size",
                          "lang_python_templates_off", "lang_python_templates"], dialog.shown_keys())
        self.assertEqual("Languages / Python", dialog.heading.get_text())

    def test_a_language_without_versions_and_built_in_templates_has_the_rest(self):
        dialog = self.open_dialog(select="Languages / Go")
        self.assertEqual(["lang_go_indent_style", "lang_go_indent_size", "lang_go_templates"], dialog.shown_keys())

    def test_a_dialect_of_sql_has_a_page_below_the_page_of_sql(self):
        dialog = self.open_dialog(select="Languages / SQL / MySQL")
        self.assertEqual(["lang_sql_mysql_indent_style", "lang_sql_mysql_indent_size", "lang_sql_mysql_templates_off",
                          "lang_sql_mysql_templates"], dialog.shown_keys())
        dialog.select_category("Languages / SQL")
        keys = dialog.shown_keys()
        self.assertIn("lang_sql_version", keys)
        self.assertIn("lang_sql_mysql_templates", keys, "a page shows the pages below it")

    def test_the_global_preferences_have_the_pages_too(self):
        dialog = self.open_dialog(scope="global", select="Languages / Go")
        self.assertIn("lang_go_templates", dialog.shown_keys())

    def test_the_search_for_template_finds_the_templates_of_the_languages(self):
        dialog = self.open_dialog()
        dialog.search.set_text("template")
        self.assertTrue(pump_until(lambda: "lang_php_templates" in dialog.shown_keys(), timeout=10))
        keys = dialog.shown_keys()
        for wanted in ("ogmkdev_templates", "lang_python_templates", "lang_php_templates_off", "lang_go_templates"):
            self.assertIn(wanted, keys)
        self.assertEqual("", dialog.message.get_text(), "not: No setting matches")

    # ------------------------------------------------------------------------------------ version and indentation

    def test_the_version_of_python_is_two_buttons_and_is_saved_to_the_section_of_python(self):
        dialog = self.open_dialog(select="Languages / Python")
        version = dialog._rows["lang_python_version"][1]
        self.assertIsInstance(version, Segmented)
        self.assertEqual("3", version.selected())
        version.set_selected(0)
        self.assertEqual("2", dialog.values()["lang_python_version"])
        dialog.save()
        self.assertIn("[*.{py,pyw,pyi}]\nogmkdev_dialect = 2", self.editorconfig())
        self.assertEqual("2", self.saved[-1]["lang_python_version"])

    def test_the_version_of_php_is_still_the_setting_it_was(self):
        dialog = self.open_dialog(select="Languages / PHP")
        self.assertIn("ogmkdev_dialect", dialog.shown_keys())
        dialog._rows["ogmkdev_dialect"][1].set_selected(list(SETTINGS_BY_KEY["ogmkdev_dialect"].choices).index("8.3"))
        dialog.save()
        self.assertIn("[*.{php,phtml,php5}]\nogmkdev_dialect = 8.3", self.editorconfig())

    def test_the_indentation_of_a_language_inherits_until_it_is_set(self):
        dialog = self.open_dialog(select="Languages / Go")
        style = dialog._rows["lang_go_indent_style"][1]
        self.assertEqual(INHERIT, style.selected() if isinstance(style, Segmented) else dialog.values()["lang_go_indent_style"])
        self.assertEqual("0", dialog.values()["lang_go_indent_size"])
        self.assertFalse(dialog._rows["lang_go_indent_style"][2].get_sensitive(), "nothing to reset")
        style.select("tab") if isinstance(style, Segmented) else None
        dialog.changed(SETTINGS_BY_KEY["lang_go_indent_style"], "tab")
        dialog._rows["lang_go_indent_size"][1].set_value(8)
        dialog.save()
        text = self.editorconfig()
        self.assertIn("[*.go]\nindent_style = tab\nindent_size = 8", text)
        reopened = self.open_dialog(select="Languages / Go")
        self.assertEqual("tab", reopened.values()["lang_go_indent_style"])
        self.assertEqual("8", reopened.values()["lang_go_indent_size"])
        self.assertEqual("4", self.open_dialog(select="Editor / Indentation").values()["indent_size"],
                         "the page of the editor is not the page of Go")

    def test_the_key_line_names_the_property_and_the_section(self):
        dialog = self.open_dialog(select="Languages / Go")
        line = dialog._rows["lang_go_indent_size"][1].get_parent()
        texts = []
        child = line.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.Box):
                inner = child.get_first_child()
                while inner is not None:
                    if isinstance(inner, Gtk.Label):
                        texts.append(inner.get_label())
                    inner = inner.get_next_sibling()
            child = child.get_next_sibling()
        self.assertTrue(any("indent_size in [*.go]" in text and "Languages / Go" in text for text in texts), texts)

    # ----------------------------------------------------------------------------------------------- the templates

    def test_the_built_in_templates_of_a_language_are_switches_that_are_on(self):
        dialog = self.open_dialog(select="Languages / PHP")
        switches = dialog._rows["lang_php_templates_off"][1]
        self.assertIsInstance(switches, SwitchList)
        expected = [t.trigger for t in templates.builtin_for("php")]
        self.assertEqual(expected, switches._names)
        self.assertTrue(all(switch.get_active() for switch in switches.switches))
        self.assertIn("fn", expected)

    def test_a_switch_turns_a_built_in_template_off_and_the_file_says_so(self):
        dialog = self.open_dialog(select="Languages / PHP")
        switches = dialog._rows["lang_php_templates_off"][1]
        switches.switches[switches._names.index("fn")].set_active(False)
        self.assertEqual("fn", dialog.values()["lang_php_templates_off"])
        dialog.save()
        self.assertIn("[*.{php,phtml,php5}]\nogmkdev_templates_off = fn", self.editorconfig())
        reopened = self.open_dialog(select="Languages / PHP")
        again = reopened._rows["lang_php_templates_off"][1]
        self.assertFalse(again.switches[again._names.index("fn")].get_active())
        self.assertTrue(again.switches[again._names.index("if")].get_active())
        again.switches[again._names.index("fn")].set_active(True)
        reopened.save()
        self.assertNotIn("ogmkdev_templates_off", self.editorconfig())

    def test_a_template_that_is_off_for_a_name_the_page_does_not_know_stays_off(self):
        self.store.apply("project", {"lang_php_templates_off": "gone,fn"})
        dialog = self.open_dialog(select="Languages / PHP")
        switches = dialog._rows["lang_php_templates_off"][1]
        switches.switches[switches._names.index("fn")].set_active(True)
        self.assertEqual("gone", dialog.values()["lang_php_templates_off"])

    def test_your_own_templates_are_rows_of_a_trigger_and_a_body_and_are_saved_one_property_each(self):
        dialog = self.open_dialog(select="Languages / Python")
        editor = dialog._rows["lang_python_templates"][1]
        self.assertIsInstance(editor, ListEditor)
        self.template_row(editor, "pr", "print(${value:x})$0")
        self.template_row(editor, "dbg", "breakpoint()\n$0")
        self.assertEqual("pr\tprint(${value:x})$0\ndbg\tbreakpoint()\\n$0", dialog.values()["lang_python_templates"])
        dialog.save()
        text = self.editorconfig()
        self.assertIn("ogmkdev_template_pr = print(${value:x})$0", text)
        self.assertIn("ogmkdev_template_dbg = breakpoint()\\n$0", text)

    def test_the_saved_templates_are_there_again_when_the_dialog_is_opened(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)\ndbg\tbreakpoint()\\n$0"})
        dialog = self.open_dialog(select="Languages / Python")
        editor = dialog._rows["lang_python_templates"][1]
        self.assertEqual(2, editor.row_count())
        entry, scroll = editor._rows[1].parts.widgets
        self.assertEqual("dbg", entry.get_text())
        buffer = scroll.get_child().get_buffer()
        self.assertEqual("breakpoint()\n$0", buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False))

    def test_a_trigger_that_is_no_trigger_is_refused_with_its_reason_and_the_old_value_stays(self):
        dialog = self.open_dialog(select="Languages / Python")
        editor = dialog._rows["lang_python_templates"][1]
        self.template_row(editor, "pr", "print($0)")
        self.assertEqual("pr\tprint($0)", dialog.values()["lang_python_templates"])
        row = self.template_row(editor, "Bad Trigger", "x")
        self.assertIn("lower case letters", dialog.message.get_text())
        self.assertEqual("pr\tprint($0)", dialog.values()["lang_python_templates"])
        row.parts.widgets[0].set_text("good")
        self.assertEqual("", dialog.message.get_text())
        self.assertEqual("pr\tprint($0)\ngood\tx", dialog.values()["lang_python_templates"])

    def test_the_same_trigger_twice_is_refused(self):
        dialog = self.open_dialog(select="Languages / Python")
        editor = dialog._rows["lang_python_templates"][1]
        self.template_row(editor, "pr", "print($0)")
        self.template_row(editor, "pr", "other")
        self.assertIn("twice", dialog.message.get_text())

    def test_a_row_is_removed_with_its_button_and_its_property_goes_from_the_file(self):
        self.store.apply("project", {"lang_python_templates": "pr\tprint($0)\ndbg\tbreakpoint()"})
        dialog = self.open_dialog(select="Languages / Python")
        editor = dialog._rows["lang_python_templates"][1]
        row = editor._rows[0]
        remove = row.box.get_last_child()
        remove.emit("clicked")
        self.assertEqual("dbg\tbreakpoint()", dialog.values()["lang_python_templates"])
        dialog.save()
        text = self.editorconfig()
        self.assertNotIn("ogmkdev_template_pr", text)
        self.assertIn("ogmkdev_template_dbg", text)

    def test_the_templates_of_every_language_are_a_page_of_the_editor(self):
        dialog = self.open_dialog(select="Editor / Code templates")
        self.assertEqual(["ogmkdev_templates"], dialog.shown_keys())
        self.template_row(dialog._rows["ogmkdev_templates"][1], "todo", "TODO: $0")
        dialog.save()
        self.assertIn("[*]\nogmkdev_template_todo = TODO: $0", self.editorconfig())

    def test_the_templates_of_the_global_preferences_go_to_the_global_file(self):
        dialog = self.open_dialog(scope="global", select="Languages / Go")
        self.template_row(dialog._rows["lang_go_templates"][1], "ife", "if err != nil {\n\treturn err\n}")
        dialog.save()
        self.assertIn("[*.go]\nogmkdev_template_ife = if err != nil {\\n\\treturn err\\n}", self.editorconfig("global"))
        self.assertFalse(os.path.exists(self.store.path_for("project")))


if __name__ == "__main__":
    unittest.main()
