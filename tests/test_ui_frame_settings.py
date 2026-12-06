"""The settings dialog: the category tree and the search, the control each UI reference makes (switches, buttons side by side,
lists as rows, the explorer and the style preview as panels), a value that is refused with its reason, the reset to the default,
and saving. The dialog writes only to the scope it is given. These tests use a project folder and a global file in a temporary
folder, never the user's own settings."""

import os
import tempfile
import unittest
from dataclasses import replace

from ogmkdev.settings import (ATTACHED_KEY, PANELS, PHP_VERSIONS, SCHEMA, SETTINGS_BY_KEY, STAGING_KEY, Panel, SettingsStore,
                              ui_of)
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, pump_until, walk

if GTK_AVAILABLE:
    from gi.repository import Gtk

    from ogmkdev.frame.setting_controls import ListEditor, Segmented, StylePreview, SwitchList
    from ogmkdev.frame.settings_dialog import UI_TYPES, SettingsDialog, colour_of, register_ui

    COLOUR_BUTTON = Gtk.ColorDialogButton if hasattr(Gtk, "ColorDialogButton") else Gtk.ColorButton
    # the control each UI reference of the dialog makes
    CONTROL_OF_UI = {"switch": Gtk.Switch, "check": Gtk.CheckButton, "spin": Gtk.SpinButton, "dropdown": Gtk.DropDown,
                     "segmented": Segmented, "colour": COLOUR_BUTTON, "entry": Gtk.Entry, "rows": ListEditor,
                     "rules": ListEditor, "pairs": ListEditor, "folders": Gtk.Box, "templates": ListEditor,
                     "builtins": SwitchList, "connections": ListEditor}

TODO_DEFAULT = "FIXME:1,XXX:2,HACK:2,TODO:3,NOTE:5"


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class SettingsDialogTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._directory.name, "project")
        os.makedirs(self.project)
        self.global_file = os.path.join(self._directory.name, "global", ".editorconfig")
        self.store = SettingsStore(self.project, global_path=self.global_file)
        self.parent = Gtk.Window()
        self.addCleanup(self.parent.destroy)
        self.saved = []

    def tearDown(self):
        self._directory.cleanup()

    def open_dialog(self, scope="project", select=""):
        dialog = SettingsDialog(self.parent, self.store, scope, select, self.saved.append)
        self.addCleanup(dialog.destroy)
        return dialog

    @staticmethod
    def pairs_rows(dialog):
        """The rows of the TODO keyword editor, each as (keyword entry, priority spin, remove button, row box)."""
        box = dialog._rows["ogmkdev_todo_keywords"][1]
        rows = []
        line = box.get_first_child().get_first_child()
        while line is not None:
            entry = line.get_first_child()
            spin = entry.get_next_sibling()
            remove = spin.get_next_sibling()
            rows.append((entry, spin, remove, line))
            line = line.get_next_sibling()
        return rows

    def test_the_categories_form_a_tree_as_deep_as_their_paths(self):
        dialog = self.open_dialog()
        paths = []
        dialog.tree_store.foreach(lambda model, _path, iterator: paths.append(model[iterator][1]) or False)
        self.assertIn("Editor / Indentation", paths)
        self.assertIn("Diagnostics / PHP", paths)
        self.assertIn("Colors / Changes", paths)

    def test_a_category_shows_its_own_settings_and_those_of_its_sub_categories(self):
        dialog = self.open_dialog(select="Diagnostics")
        keys = dialog.shown_keys()
        self.assertIn("ogmkdev_diagnostic_php_function", keys)
        self.assertIn("ogmkdev_diagnostic_css_braces", keys)
        self.assertNotIn("indent_size", keys)
        dialog.select_category("Diagnostics / PHP")
        self.assertEqual(sorted(dialog.shown_keys()),
                         ["ogmkdev_diagnostic_php_function", "ogmkdev_diagnostic_php_partial_application"])

    def test_the_search_finds_settings_in_every_category(self):
        dialog = self.open_dialog()
        dialog.search.set_text("php")
        # the search entry searches a moment after the text changed, so the main loop runs until the results are there
        self.assertTrue(pump_until(lambda: "ogmkdev_diagnostic_php_function" in dialog.shown_keys(), timeout=10))
        keys = dialog.shown_keys()
        self.assertIn("ogmkdev_dialect", keys)
        self.assertNotIn("indent_size", keys)

    def test_a_value_that_is_not_valid_is_refused_with_its_reason_and_the_old_value_stays(self):
        dialog = self.open_dialog(select="TODO")
        keyword = self.pairs_rows(dialog)[0][0]
        keyword.insert_text("1", 0)  # a digit in front: "1FIXME" is no keyword
        self.assertIn("KEYWORD:PRIORITY", dialog.message.get_text())
        self.assertEqual(dialog.values()["ogmkdev_todo_keywords"], TODO_DEFAULT)
        keyword.set_text("BUGS")
        self.assertEqual(dialog.message.get_text(), "")
        self.assertEqual(dialog.values()["ogmkdev_todo_keywords"], "BUGS:1,XXX:2,HACK:2,TODO:3,NOTE:5")

    def test_a_keyword_is_added_and_removed_with_its_row(self):
        dialog = self.open_dialog(select="TODO")
        self.assertEqual(len(self.pairs_rows(dialog)), 5)
        dialog._rows["ogmkdev_todo_keywords"][1].get_last_child().emit("clicked")  # "Add a keyword"
        rows = self.pairs_rows(dialog)
        self.assertEqual(len(rows), 6)
        rows[-1][0].set_text("BUG")
        self.assertEqual(dialog.values()["ogmkdev_todo_keywords"], TODO_DEFAULT + ",BUG:1")
        rows[0][2].emit("clicked")  # removes FIXME
        self.assertEqual(dialog.values()["ogmkdev_todo_keywords"], "XXX:2,HACK:2,TODO:3,NOTE:5,BUG:1")

    def test_an_attached_folder_is_listed_removed_and_saved_to_the_project_settings(self):
        os.makedirs(os.path.join(self._directory.name, "lib"))
        self.store.apply("project", {ATTACHED_KEY: "../lib"})
        dialog = self.open_dialog(scope="project", select="File Tree / Folders")
        rows_box = dialog._rows[ATTACHED_KEY][1].get_first_child()
        line = rows_box.get_first_child()
        self.assertEqual(line.get_first_child().get_label(), "../lib")
        line.get_first_child().get_next_sibling().emit("clicked")  # the remove button of the row
        self.assertEqual(dialog.values()[ATTACHED_KEY], "")
        dialog.save()
        self.assertEqual(SettingsStore(self.project).read("project"), {ATTACHED_KEY: ""})
        self.assertEqual(self.saved[-1][ATTACHED_KEY], "")

    def test_the_attached_folders_are_not_edited_in_the_global_preferences(self):
        dialog = self.open_dialog(scope="global", select="File Tree / Folders")
        self.assertNotIn(ATTACHED_KEY, dialog.shown_keys())

    def test_a_colour_is_chosen_with_the_picker_and_kept_in_capitals(self):
        dialog = self.open_dialog(select="Colors / Changes")
        dialog._rows["ogmkdev_change_color_added"][1].set_rgba(colour_of("#112233"))
        self.assertEqual(dialog.values()["ogmkdev_change_color_added"], "#112233")

    def test_reset_puts_back_the_default_and_rebuilds_the_page(self):
        dialog = self.open_dialog(select="Editor / Indentation")
        dialog._rows["indent_size"][1].set_value(2)
        self.assertEqual(dialog.values()["indent_size"], "2")
        dialog._rows["indent_size"][2].emit("clicked")
        self.assertEqual(dialog.values()["indent_size"], "4")
        self.assertEqual(dialog._rows["indent_size"][1].get_value(), 4)

    def test_saving_writes_the_changed_value_to_the_project_file_only(self):
        dialog = self.open_dialog(scope="project", select="Editor / Indentation")
        dialog._rows["indent_size"][1].set_value(2)
        dialog.save()
        self.assertEqual(SettingsStore(self.project).read("project"), {"indent_size": "2"})
        self.assertFalse(os.path.exists(self.global_file))
        self.assertEqual(self.saved[-1]["indent_size"], "2")

    def test_saving_without_a_change_creates_no_file(self):
        dialog = self.open_dialog(scope="project")
        dialog.save()
        self.assertFalse(os.path.exists(os.path.join(self.project, ".editorconfig")))

    def test_a_checkbox_toggles_the_boolean_setting(self):
        dialog = self.open_dialog(select="Editor / Files")
        dialog._rows["trim_trailing_whitespace"][1].set_active(True)
        self.assertEqual(dialog.values()["trim_trailing_whitespace"], "true")
        dialog._rows["trim_trailing_whitespace"][1].set_active(False)
        self.assertEqual(dialog.values()["trim_trailing_whitespace"], "false")

    def test_a_php_setting_of_the_global_file_is_shown_from_its_own_section(self):
        os.makedirs(os.path.dirname(self.global_file))
        with open(self.global_file, "w", encoding="utf-8") as handle:
            handle.write(f"[*.php]\nogmkdev_dialect = {PHP_VERSIONS[0]}\n")
        dialog = self.open_dialog(scope="global", select="Languages / PHP")
        self.assertEqual(dialog.values()["ogmkdev_dialect"], PHP_VERSIONS[0])

    # ------------------------------------------------------------ lists as rows

    @staticmethod
    def press(editor, index, tip):
        """Clicks the button of a row of a list that has this tooltip."""
        child = editor._rows[index].box.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.Button) and child.get_tooltip_text() == tip:
                child.emit("clicked")
                return
            child = child.get_next_sibling()
        raise AssertionError(f"row {index} has no button {tip!r}")

    def test_a_list_of_names_is_rows_and_is_written_as_one_comma_text(self):
        dialog = self.open_dialog(select="File Tree / Folders")
        editor = dialog._rows["ogmkdev_test_roots"][1]
        self.assertIsInstance(editor, ListEditor)
        self.assertEqual(editor.rows(), ["tests", "test", "spec"])
        editor.add("e2e", focus=False)
        self.assertEqual(dialog.values()["ogmkdev_test_roots"], "tests,test,spec,e2e")
        self.assertTrue(dialog._rows["ogmkdev_test_roots"][2].get_sensitive(), "it differs from the default now")
        dialog.save()
        self.assertEqual(SettingsStore(self.project).read("project"), {"ogmkdev_test_roots": "tests,test,spec,e2e"})
        self.assertEqual(self.saved[-1]["ogmkdev_test_roots"], "tests,test,spec,e2e")

    def test_the_rows_a_file_has_are_the_rows_the_page_shows(self):
        self.store.apply("project", {"ogmkdev_exclude": ".git, vendor,  dist"})
        dialog = self.open_dialog(select="File Tree / Ignored")
        self.assertEqual(dialog._rows["ogmkdev_exclude"][1].rows(), [".git", "vendor", "dist"])

    def test_a_list_may_be_emptied_and_an_empty_list_is_saved_as_a_value(self):
        dialog = self.open_dialog(select="File Tree / Ignored")
        editor = dialog._rows["ogmkdev_exclude"][1]
        for row in list(editor._rows):
            editor.remove(row)
        self.assertEqual(dialog.values()["ogmkdev_exclude"], "")
        dialog.save()
        self.assertEqual(SettingsStore(self.project).read("project"), {"ogmkdev_exclude": ""},
                         "nothing is ignored: that is not the default, so it is written")

    def test_a_blank_row_is_not_part_of_the_text(self):
        dialog = self.open_dialog(select="File Tree / Folders")
        editor = dialog._rows["ogmkdev_test_roots"][1]
        editor.add_button.emit("clicked")  # an empty row below the three
        self.assertEqual(dialog.values()["ogmkdev_test_roots"], "tests,test,spec")
        self.assertFalse(dialog._rows["ogmkdev_test_roots"][2].get_sensitive(), "and it is still the default")

    def test_reset_puts_back_the_rows_of_a_list(self):
        dialog = self.open_dialog(select="File Tree / Ignored")
        default = SETTINGS_BY_KEY["ogmkdev_exclude"].default
        dialog._rows["ogmkdev_exclude"][1].add("dist", focus=False)
        self.assertEqual(dialog.values()["ogmkdev_exclude"], default + ",dist")
        dialog._rows["ogmkdev_exclude"][2].emit("clicked")
        self.assertEqual(dialog.values()["ogmkdev_exclude"], default)
        self.assertEqual(dialog._rows["ogmkdev_exclude"][1].rows(), default.split(","))

    def test_the_folder_rules_are_a_name_and_a_role_and_the_order_is_the_order_they_are_tried(self):
        self.store.apply("project", {"ogmkdev_folder_rules": "web=assets; docs=none"})
        dialog = self.open_dialog(select="File Tree / Rules")
        editor = dialog._rows["ogmkdev_folder_rules"][1]
        self.assertEqual(editor.rows(), ["web=assets", "docs=none"])
        dropdown = editor._rows[0].parts.widgets[1]
        self.assertEqual(dropdown.get_selected_item().get_string(), "Assets", "the roles are worded")
        dropdown.set_selected(2)  # source, test, build, ...
        self.assertEqual(dialog.values()["ogmkdev_folder_rules"], "web=build; docs=none")
        self.press(editor, 1, "Move this row up")
        self.assertEqual(dialog.values()["ogmkdev_folder_rules"], "docs=none; web=build")
        editor.add("*_api=test", focus=False)
        self.assertEqual(dialog.values()["ogmkdev_folder_rules"], "docs=none; web=build; *_api=test")

    def test_the_keywords_are_a_keyword_and_a_priority_each(self):
        dialog = self.open_dialog(select="TODO")
        editor = dialog._rows["ogmkdev_todo_keywords"][1]
        self.assertEqual(editor.rows(), ["FIXME:1", "XXX:2", "HACK:2", "TODO:3", "NOTE:5"])
        entry, spin = editor._rows[3].parts.widgets
        spin.set_value(4)
        self.assertEqual(dialog.values()["ogmkdev_todo_keywords"], "FIXME:1,XXX:2,HACK:2,TODO:4,NOTE:5")

    def test_the_machines_of_staging_are_a_name_and_an_address_each(self):
        self.store.apply("project", {STAGING_KEY: "eu=ssh://deploy@eu.example.com/run/podman.sock; lab=tcp://10.0.0.5:8888"})
        dialog = self.open_dialog(select="Staging / Machines")
        self.assertEqual(["ogmkdev_staging_connections", "ogmkdev_staging_refresh", "ogmkdev_staging_timeout"], dialog.shown_keys())
        editor = dialog._rows[STAGING_KEY][1]
        self.assertIsInstance(editor, ListEditor)
        self.assertEqual(editor.rows(), ["eu=ssh://deploy@eu.example.com/run/podman.sock", "lab=tcp://10.0.0.5:8888"])
        name, address = editor._rows[1].parts.widgets
        self.assertEqual(("lab", "tcp://10.0.0.5:8888"), (name.get_text(), address.get_text()))
        self.assertEqual("Add a machine", editor.add_button.get_tooltip_text())
        editor.add("dev=unix", focus=False)  # the socket of the user, wherever it is
        self.assertEqual(dialog.values()[STAGING_KEY],
                         "eu=ssh://deploy@eu.example.com/run/podman.sock; lab=tcp://10.0.0.5:8888; dev=unix")
        dialog.save()
        self.assertEqual(SettingsStore(self.project).read("project")[STAGING_KEY],
                         "eu=ssh://deploy@eu.example.com/run/podman.sock; lab=tcp://10.0.0.5:8888; dev=unix")

    def test_a_machine_with_a_password_is_refused_with_its_reason_and_the_old_value_stays(self):
        self.store.apply("project", {STAGING_KEY: "eu=unix:///run/user/1000/podman/podman.sock"})
        dialog = self.open_dialog(select="Staging / Machines")
        editor = dialog._rows[STAGING_KEY][1]
        name, address = editor._rows[0].parts.widgets
        address.set_text("ssh://deploy:hunter2@eu.example.com/run/podman.sock")
        message = dialog.message.get_text()
        self.assertIn("a connection holds no password", message)
        self.assertNotIn("hunter2", message, "the reason never repeats the secret")
        self.assertEqual("eu=unix:///run/user/1000/podman/podman.sock", dialog.values()[STAGING_KEY])
        dialog.save()
        self.assertEqual("eu=unix:///run/user/1000/podman/podman.sock", SettingsStore(self.project).read("project")[STAGING_KEY])
        with open(self.store.path_for("project"), encoding="utf-8") as handle:
            self.assertNotIn("hunter2", handle.read(), "no secret reaches a settings file by the dialog")
        address.set_text("ssh://deploy@eu.example.com/run/podman.sock?identity=/home/deploy/.ssh/eu")
        self.assertEqual("", dialog.message.get_text())
        self.assertEqual("eu=ssh://deploy@eu.example.com/run/podman.sock?identity=/home/deploy/.ssh/eu", dialog.values()[STAGING_KEY])

    def test_a_machine_with_tls_a_bad_name_or_a_name_twice_is_refused(self):
        dialog = self.open_dialog(select="Staging / Machines")
        editor = dialog._rows[STAGING_KEY][1]
        for row, reason in (("eu=https://eu.example.com/podman", "TLS"), ("bad name=unix", "is no name for a connection"),
                            ("eu=unix", ""), ("eu=tcp://10.0.0.5:8888", "a connection of this name already")):
            editor.add(row, focus=False)
            if reason:
                self.assertIn(reason, dialog.message.get_text(), row)
            else:
                self.assertEqual("", dialog.message.get_text(), row)
            if reason:
                editor.remove(editor._rows[-1])
        self.assertEqual("eu=unix", dialog.values()[STAGING_KEY])

    # ------------------------------------------------------------ the control of each UI reference

    def test_every_setting_is_shown_with_the_control_of_its_reference(self):
        dialog = self.open_dialog(scope="project")
        paths = []
        dialog.tree_store.foreach(lambda model, _path, iterator: paths.append(model[iterator][1]) or False)
        seen = set()
        for path in paths:
            dialog.select_category(path)
            for key in dialog.shown_keys():
                reference = ui_of(SETTINGS_BY_KEY[key])
                self.assertIsInstance(dialog._rows[key][1], CONTROL_OF_UI[reference], f"{key} ({reference})")
                seen.add(reference)
        self.assertEqual(seen, {"switch", "spin", "segmented", "dropdown", "colour", "rows", "rules", "pairs", "folders",
                                "templates", "builtins", "connections"})

    def test_a_choice_that_is_on_or_off_is_a_switch(self):
        dialog = self.open_dialog(select="Editor / Cursor")
        blink = dialog._rows["ogmkdev_cursor_blink"][1]
        self.assertIsInstance(blink, Gtk.Switch)
        self.assertTrue(blink.get_active())
        blink.set_active(False)
        self.assertEqual(dialog.values()["ogmkdev_cursor_blink"], "off")
        self.assertTrue(dialog._rows["ogmkdev_cursor_blink"][2].get_sensitive())
        blink.set_active(True)
        self.assertEqual(dialog.values()["ogmkdev_cursor_blink"], "on")
        self.assertFalse(dialog._rows["ogmkdev_cursor_blink"][2].get_sensitive())

    def test_a_boolean_is_a_switch_too(self):
        dialog = self.open_dialog(select="Editor / Files")
        trim = dialog._rows["trim_trailing_whitespace"][1]
        self.assertIsInstance(trim, Gtk.Switch)
        self.assertFalse(trim.get_active())
        trim.set_active(True)
        self.assertEqual(dialog.values()["trim_trailing_whitespace"], "true")
        self.assertTrue(dialog._rows["insert_final_newline"][1].get_active(), "a switch shows the default that is on")

    def test_a_few_short_choices_are_buttons_side_by_side_and_worded(self):
        dialog = self.open_dialog(select="Editor / Cursor")
        style = dialog._rows["ogmkdev_cursor_style"][1]
        self.assertIsInstance(style, Segmented)
        self.assertEqual([button.get_label() for button in style.buttons], ["Line", "Block", "Underline"])
        self.assertEqual(style.selected(), "line")
        style.buttons[1].emit("clicked")
        self.assertEqual(dialog.values()["ogmkdev_cursor_style"], "block")
        dialog.select_category("Editor / Files")
        self.assertEqual([b.get_label() for b in dialog._rows["end_of_line"][1].buttons], ["LF", "CRLF", "CR"])
        self.assertEqual([b.get_label() for b in dialog._rows["charset"][1].buttons], ["UTF-8", "UTF-8 BOM", "Latin-1"])

    def test_reset_puts_a_button_back_down_and_a_switch_back_on(self):
        dialog = self.open_dialog(select="Editor / Cursor")
        dialog._rows["ogmkdev_cursor_style"][1].buttons[2].emit("clicked")
        dialog._rows["ogmkdev_cursor_blink"][1].set_active(False)
        dialog._rows["ogmkdev_cursor_style"][2].emit("clicked")
        self.assertEqual((dialog.values()["ogmkdev_cursor_style"], dialog._rows["ogmkdev_cursor_style"][1].selected()),
                         ("line", "line"))
        dialog._rows["ogmkdev_cursor_blink"][2].emit("clicked")
        self.assertTrue(dialog._rows["ogmkdev_cursor_blink"][1].get_active())

    def test_many_choices_are_a_drop_down(self):
        dialog = self.open_dialog(scope="global", select="Languages / PHP")
        dropdown = dialog._rows["ogmkdev_dialect"][1]
        self.assertIsInstance(dropdown, Gtk.DropDown)
        dropdown.set_selected(2)
        self.assertEqual(dialog.values()["ogmkdev_dialect"], PHP_VERSIONS[2])

    def test_the_four_severities_are_buttons(self):
        dialog = self.open_dialog(select="Diagnostics / PHP")
        severity = dialog._rows["ogmkdev_diagnostic_php_function"][1]
        self.assertEqual([button.get_label() for button in severity.buttons], ["Error", "Warning", "Hint", "Off"])
        severity.buttons[3].emit("clicked")
        self.assertEqual(dialog.values()["ogmkdev_diagnostic_php_function"], "off")

    def test_the_rows_of_a_wide_control_stand_below_the_label(self):
        dialog = self.open_dialog(select="File Tree / Ignored")
        editor = dialog._rows["ogmkdev_exclude"][1]
        line = editor.get_parent()
        self.assertEqual(line.get_orientation(), Gtk.Orientation.VERTICAL, "the label on top, the rows below it")
        self.assertIs(line.get_last_child(), editor)

    # ------------------------------------------------------------ the panels

    def test_the_explorer_stands_at_the_top_of_file_tree_in_the_project_settings_only(self):
        dialog = self.open_dialog(scope="project", select="File Tree")
        self.assertIsNotNone(dialog._explorer)
        self.assertIs(dialog.page.get_first_child().get_next_sibling().get_next_sibling(), dialog._explorer)
        self.assertEqual(dialog.shown_keys()[0], "ogmkdev_source_roots", "and the lists follow it")
        outside = self.open_dialog(scope="global", select="File Tree")
        self.assertIsNone(outside._explorer)
        self.assertIn("ogmkdev_source_roots", outside.shown_keys())

    def test_the_explorer_is_made_when_its_page_is_first_shown(self):
        dialog = self.open_dialog(scope="project", select="Editor")
        self.assertIsNone(dialog._explorer)
        dialog.select_category("File Tree")
        first = dialog._explorer
        self.assertIsNotNone(first)
        dialog.select_category("Editor")
        dialog.select_category("File Tree")
        self.assertIs(dialog._explorer, first, "kept for the pages after it")

    def test_a_page_below_file_tree_has_no_explorer_and_a_search_has_no_panels(self):
        dialog = self.open_dialog(scope="project", select="File Tree / Folders")
        self.assertNotIn(dialog._explorer, list(walk(dialog.page)))
        dialog.select_category("Colors / TODO / FIXME")
        dialog.search.set_text("fixme")
        self.assertTrue(pump_until(lambda: dialog.heading.get_text() == "Search: fixme", timeout=10))
        self.assertIn("ogmkdev_todo_fixme_bold", dialog.shown_keys())
        self.assertEqual([widget for widget in walk(dialog.page) if isinstance(widget, StylePreview)], [])

    def test_the_preview_of_a_todo_style_follows_its_settings(self):
        dialog = self.open_dialog(select="Colors / TODO / FIXME")
        previews = [widget for widget in walk(dialog.page) if isinstance(widget, StylePreview)]
        self.assertEqual([preview.sample for preview in previews], ["FIXME"])
        preview = previews[0]
        self.assertIn('foreground="#FFFFFF"', preview.markup)
        self.assertIn('background="#CF222E"', preview.markup)
        self.assertIn('weight="bold"', preview.markup)
        dialog._rows["ogmkdev_todo_fixme_bold"][1].set_active(False)
        self.assertNotIn("weight", preview.markup)
        dialog._rows["ogmkdev_todo_fixme_italic"][1].set_active(True)
        dialog._rows["ogmkdev_todo_fixme_underline"][1].set_active(True)
        dialog._rows["ogmkdev_todo_fixme_strike_through"][1].set_active(True)
        for part in ('style="italic"', 'underline="single"', 'strikethrough="true"'):
            self.assertIn(part, preview.markup)
        dialog._rows["ogmkdev_todo_fixme_color_background"][1].set_rgba(colour_of("#112233"))
        self.assertIn('background="#112233"', preview.markup)
        dialog._rows["ogmkdev_todo_fixme_color_text"][1].set_rgba(colour_of("#445566"))
        self.assertIn('foreground="#445566"', preview.markup)

    def test_a_category_with_several_styles_shows_a_preview_for_each(self):
        dialog = self.open_dialog(select="Colors / TODO")
        samples = [widget.sample for widget in walk(dialog.page) if isinstance(widget, StylePreview)]
        self.assertEqual(samples, ["BUG", "FIXME", "XXX", "HACK", "TODO", "NOTE"])
        self.assertEqual(dialog.shown_keys()[0], "ogmkdev_todo_color_text", "each above the settings of its own style")

    def test_a_reset_of_a_style_setting_shows_in_the_preview_of_the_rebuilt_page(self):
        dialog = self.open_dialog(select="Colors / TODO / FIXME")
        dialog._rows["ogmkdev_todo_fixme_color_background"][1].set_rgba(colour_of("#112233"))
        dialog._rows["ogmkdev_todo_fixme_color_background"][2].emit("clicked")
        preview = next(widget for widget in walk(dialog.page) if isinstance(widget, StylePreview))
        self.assertIn('background="#CF222E"', preview.markup)

    # ------------------------------------------------------------ the UI references are registered by name

    def test_every_reference_the_schema_names_is_registered(self):
        for setting in SCHEMA:
            self.assertIn(ui_of(setting), UI_TYPES, setting.key)
        for panel in PANELS:
            self.assertIn(panel.ui, UI_TYPES, panel.key)

    def test_a_new_reference_is_registered_by_name_and_a_setting_that_names_it_is_shown_with_it(self):
        made = []

        def build(dialog, setting):
            made.append((setting.key, dialog.text_of(setting)))
            return Gtk.Label(label="*" * int(dialog.text_of(setting)))

        register_ui("stars", build)
        self.addCleanup(UI_TYPES.pop, "stars", None)
        dialog = self.open_dialog()
        setting = replace(SETTINGS_BY_KEY["indent_size"], ui="stars")
        dialog._row_for(setting)
        self.assertEqual(made, [("indent_size", "4")])
        self.assertEqual(dialog._rows["indent_size"][1].get_label(), "****")
        self.assertFalse(UI_TYPES["stars"].wide, "beside the label, as most are")

    def test_a_wide_reference_stands_below_the_label_and_a_name_registered_again_is_replaced(self):
        register_ui("stars", lambda dialog, setting: Gtk.Label(label="one"), wide=True)
        self.addCleanup(UI_TYPES.pop, "stars", None)
        register_ui("stars", lambda dialog, setting: Gtk.Label(label="two"), wide=True)
        dialog = self.open_dialog()
        line = dialog._row_for(replace(SETTINGS_BY_KEY["indent_size"], ui="stars"))
        self.assertEqual(dialog._rows["indent_size"][1].get_label(), "two")
        self.assertEqual(line.get_orientation(), Gtk.Orientation.VERTICAL)

    def test_a_name_nobody_registered_is_shown_the_way_its_type_is(self):
        setting = replace(SETTINGS_BY_KEY["indent_size"], ui="nobody-registered-this")
        self.assertIs(SettingsDialog._ui_type(setting), UI_TYPES["spin"])
        self.assertIs(SettingsDialog._ui_type(replace(SETTINGS_BY_KEY["ogmkdev_exclude"], ui="nobody")), UI_TYPES["rows"])

    def test_a_panel_without_a_registered_reference_says_so(self):
        dialog = self.open_dialog()
        label = dialog._panel_for(Panel("p", "A preview", "Editor", "nobody-registered-this"))
        self.assertIsInstance(label, Gtk.Label)
        self.assertIn("no such UI", label.get_text())

    def test_what_a_reference_reads_is_what_the_dialog_holds_and_what_it_reports_is_checked(self):
        dialog = self.open_dialog()
        setting = SETTINGS_BY_KEY["indent_size"]
        self.assertEqual(dialog.text_of(setting), "4")
        dialog.changed(setting, "6")
        self.assertEqual((dialog.text_of(setting), dialog.values()["indent_size"]), ("6", "6"))
        dialog.changed(setting, "wide")
        self.assertIn("whole number", dialog.message.get_text())
        self.assertEqual(dialog.text_of(setting), "6", "a text that is refused changes nothing")

    def test_a_follower_is_called_with_each_change_as_long_as_the_page_is_shown(self):
        dialog = self.open_dialog(select="Editor / Indentation")
        setting = SETTINGS_BY_KEY["indent_size"]
        seen = []
        dialog.follow("indent_size", lambda: seen.append(dialog.text_of(setting)))
        dialog.changed(setting, "8")
        self.assertEqual(seen, ["8"])
        dialog.select_category("Editor / Files")  # another page: what followed the old one is gone
        dialog.changed(setting, "3")
        self.assertEqual(seen, ["8"])


if __name__ == "__main__":
    unittest.main()
