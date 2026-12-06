"""The Run Configurations dialog: a new configuration is made of a kind whose type names its debugger (a shell script, a Python
script, a native program with GDB, a PHP script with XDebug) and saved to the .run folder; a saved one is edited with its name
and its type kept; a name that exists is not overwritten; a configuration of a type that is not listed is shown only.

Needs PyGObject with GTK 4, a display (run under xvfb-run) and libhowl.so; otherwise it is skipped.
"""

import os
import tempfile
import unittest

from ogmkdev import runconfig
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase

if GTK_AVAILABLE:
    from gi.repository import Gtk


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class RunConfigurationDialogTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.project = os.path.join(self._directory.name, "project")
        os.makedirs(self.project)
        self.parent = Gtk.Window()
        self.addCleanup(self.parent.destroy)
        self.saved = []

    def tearDown(self):
        self._directory.cleanup()

    def open_dialog(self):
        from ogmkdev.frame.runconfig_dialog import RunConfigurationDialog

        dialog = RunConfigurationDialog(self.parent, self.project, self.saved.append)
        self.addCleanup(dialog.destroy)
        return dialog

    def saved_file(self, name):
        return runconfig.load(runconfig.configuration_path(self.project, name))

    def test_a_new_configuration_is_saved_to_the_run_folder_and_runs_its_command(self):
        dialog = self.open_dialog()
        dialog.name.set_text("tests")
        dialog.field("SCRIPT_TEXT").set_text('python3 -m unittest "$@"')
        dialog.field("PARAMETERS").set_text("-v")
        dialog.folder.set_text("$PROJECT_DIR$/src")
        dialog.environment.get_buffer().set_text("MODE=dev")
        dialog.save()
        self.assertTrue(os.path.isfile(runconfig.configuration_path(self.project, "tests")))
        self.assertEqual(self.saved, ["tests"])
        spec = self.saved_file("tests").to_process(self.project)
        self.assertEqual(spec.argv, ["/bin/sh", "-c", 'python3 -m unittest "$@"', "sh", "-v"])
        self.assertEqual(spec.cwd, os.path.join(self.project, "src"))
        self.assertEqual(spec.env["MODE"], "dev")

    def test_a_saved_configuration_is_edited_and_keeps_its_name(self):
        dialog = self.open_dialog()
        dialog.name.set_text("tests")
        dialog.field("SCRIPT_TEXT").set_text("make test")
        dialog.save()
        self.assertFalse(dialog.name.get_editable())  # the name is the file name: it does not change when edited
        dialog.field("SCRIPT_TEXT").set_text("make check")
        dialog.save()
        self.assertEqual(self.saved_file("tests").option("SCRIPT_TEXT"), "make check")
        self.assertEqual(self.saved, ["tests", "tests"])

    def test_a_name_that_exists_is_not_overwritten(self):
        first = self.open_dialog()
        first.name.set_text("tests")
        first.field("SCRIPT_TEXT").set_text("make test")
        first.save()
        second = self.open_dialog()
        second.name.set_text("tests")
        second.field("SCRIPT_TEXT").set_text("make clean")
        second.save()
        self.assertIn("exists", second.message.get_text())
        self.assertEqual(self.saved_file("tests").option("SCRIPT_TEXT"), "make test")

    def test_an_empty_command_or_a_wrong_environment_line_is_refused_and_nothing_is_written(self):
        dialog = self.open_dialog()
        dialog.name.set_text("empty")
        dialog.save()
        self.assertIn("empty", dialog.message.get_text())
        dialog.field("SCRIPT_TEXT").set_text("make")
        dialog.environment.get_buffer().set_text("broken line")
        dialog.save()
        self.assertIn("KEY=VALUE", dialog.message.get_text())
        self.assertFalse(os.path.exists(runconfig.configuration_path(self.project, "empty")))

    def test_a_configuration_of_a_type_that_is_not_listed_is_shown_but_not_edited_here(self):
        app = runconfig.parse('<configuration name="app" type="PhpLocalRunConfigurationType" factoryName="PHP Script">'
                              '<option name="SCRIPT_NAME" value="$PROJECT_DIR$/main.php" /></configuration>')
        runconfig.save(app, runconfig.configuration_path(self.project, "app"))
        dialog = self.open_dialog()
        dialog.list.select_row(dialog.list.get_row_at_index(0))
        self.assertFalse(dialog._save_button.get_sensitive())
        self.assertFalse(dialog.pages.get_visible())
        self.assertIn("of the type PhpLocalRunConfigurationType", dialog.message.get_text())
        dialog.save()  # nothing is written for what is edited in its file
        self.assertIn("SCRIPT_NAME", open(runconfig.configuration_path(self.project, "app"), encoding="utf-8").read())
        self.assertEqual(self.saved, [])

    def test_a_shell_configuration_that_runs_a_script_file_is_edited_in_its_file(self):
        script = runconfig.RunConfiguration(name="deploy", type=runconfig.SHELL_TYPE, factory=runconfig.SHELL_FACTORY)
        script.set_option("SCRIPT_PATH", "$PROJECT_DIR$/deploy.sh")
        runconfig.save(script, runconfig.configuration_path(self.project, "deploy"))
        dialog = self.open_dialog()
        dialog.list.select_row(dialog.list.get_row_at_index(0))
        self.assertFalse(dialog._save_button.get_sensitive())
        self.assertIn("runs a script file", dialog.message.get_text())

    def test_the_type_list_names_the_debugger_of_each_kind(self):
        dialog = self.open_dialog()
        model = dialog.kind_choice.get_model()
        self.assertEqual([model.get_string(number) for number in range(model.get_n_items())],
                         ["Shell script (no debugger)", "Python script (no debugger)", "Native program (GDB)",
                          "PHP script (XDebug)", "Unit tests (no debugger)"])
        self.assertEqual(dialog.kind().key, "shell")
        self.assertTrue(dialog.kind_choice.get_sensitive())

    def test_each_kind_shows_the_lines_of_its_own(self):
        dialog = self.open_dialog()
        for kind in runconfig.KINDS:
            dialog.choose(kind.key)
            self.assertEqual(dialog.pages.get_visible_child_name(), kind.key)
            self.assertEqual(dialog.about.get_text(), kind.about)
            self.assertEqual(list(dialog.fields[kind.key]), [line.option for line in kind.fields])

    def test_a_native_program_is_made_with_gdb_and_kept_as_one_when_it_is_edited(self):
        dialog = self.open_dialog()
        dialog.choose("gdb")
        dialog.name.set_text("app")
        dialog.save()
        self.assertIn("program is empty", dialog.message.get_text())
        dialog.field("PROGRAM").set_text("$PROJECT_DIR$/build/app")
        dialog.field("ARGUMENTS").set_text("--size 3")
        dialog.field("DEBUGGER").set_text("gdb-multiarch")
        dialog.folder.set_text("$PROJECT_DIR$/build")
        dialog.environment.get_buffer().set_text("MODE=dev")
        dialog.save()
        config = self.saved_file("app")
        self.assertEqual((config.type, config.factory), (runconfig.GDB_TYPE, runconfig.GDB_FACTORY))
        self.assertEqual(config.options, {"PROGRAM": "$PROJECT_DIR$/build/app", "ARGUMENTS": "--size 3",
                                          "DEBUGGER": "gdb-multiarch", "WORKING_DIRECTORY": "$PROJECT_DIR$/build"})
        self.assertEqual(config.envs, {"MODE": "dev"})
        self.assertEqual(self.saved, ["app"])
        # shown again: the form of its kind, its fields, and a type that does not change
        self.assertEqual(dialog.kind().key, "gdb")
        self.assertEqual(dialog.field("PROGRAM").get_text(), "$PROJECT_DIR$/build/app")
        self.assertFalse(dialog.kind_choice.get_sensitive())
        dialog.field("DEBUGGER").set_text("")
        dialog.save()
        edited = self.saved_file("app")
        self.assertEqual(edited.type, runconfig.GDB_TYPE)
        self.assertNotIn("DEBUGGER", edited.options)

    def test_a_php_script_is_made_with_xdebug_and_a_port_that_is_no_port_is_refused(self):
        dialog = self.open_dialog()
        dialog.choose("xdebug")
        dialog.name.set_text("console")
        dialog.field("SCRIPT_NAME").set_text("$PROJECT_DIR$/bin/console")
        dialog.field("PARAMETERS").set_text("cache:clear")
        dialog.field("PORT").set_text("http")
        dialog.save()
        self.assertIn("port", dialog.message.get_text())
        self.assertFalse(os.path.exists(runconfig.configuration_path(self.project, "console")))
        dialog.field("PORT").set_text("9003")
        dialog.field("INTERPRETER").set_text("php8.3")
        dialog.save()
        config = self.saved_file("console")
        self.assertEqual((config.type, config.factory), (runconfig.XDEBUG_TYPE, runconfig.XDEBUG_FACTORY))
        self.assertEqual(config.options["PORT"], "9003")
        self.assertEqual(config.options["INTERPRETER"], "php8.3")
        self.assertEqual(config.options["PARAMETERS"], "cache:clear")

    def test_a_python_script_is_made_and_edited_with_what_the_form_does_not_show_kept(self):
        app = runconfig.parse('<configuration name="app" type="PythonConfigurationType" factoryName="Python">'
                              '<option name="SCRIPT_NAME" value="$PROJECT_DIR$/main.py" />'
                              '<option name="INTERPRETER_OPTIONS" value="-O" /></configuration>')
        runconfig.save(app, runconfig.configuration_path(self.project, "app"))
        dialog = self.open_dialog()
        dialog.list.select_row(dialog.list.get_row_at_index(0))
        self.assertTrue(dialog._save_button.get_sensitive())
        self.assertEqual(dialog.kind().key, "python")
        self.assertEqual(dialog.field("SCRIPT_NAME").get_text(), "$PROJECT_DIR$/main.py")
        dialog.field("SDK_HOME").set_text("pypy3")
        dialog.save()
        edited = self.saved_file("app")
        self.assertEqual(edited.option("SDK_HOME"), "pypy3")
        self.assertEqual(edited.option("INTERPRETER_OPTIONS"), "-O")
        self.assertEqual(edited.to_process(self.project).argv[:2], ["pypy3", "-O"])

    def test_a_new_configuration_starts_as_the_kind_chosen_for_the_last_one(self):
        dialog = self.open_dialog()
        dialog.choose("xdebug")
        dialog.name.set_text("console")
        dialog.field("SCRIPT_NAME").set_text("bin/console")
        dialog.save()  # shows the saved one, whose type is its own
        self.assertEqual(dialog.kind().key, "xdebug")
        dialog.new_configuration()
        self.assertEqual(dialog.kind().key, "xdebug")
        self.assertTrue(dialog.kind_choice.get_sensitive())
        self.assertEqual(dialog.field("SCRIPT_NAME").get_text(), "")  # nothing of the one before
        dialog.new_configuration("shell")
        self.assertEqual(dialog.kind().key, "shell")

    def test_unit_tests_are_made_with_a_runner_chosen_from_the_list(self):
        from ogmkdev import testing

        dialog = self.open_dialog()
        dialog.choose("tests")
        runner = dialog.field("RUNNER")
        model = runner.get_model()
        self.assertEqual([model.get_string(number) for number in range(model.get_n_items())], list(testing.RUNNER_NAMES))
        self.assertEqual(runner.get_text(), "PHPUnit")  # a choice is always one of the choices
        dialog.name.set_text("fast")
        runner.set_text("pytest")
        dialog.field("PARAMETERS").set_text("-k fast")
        dialog.folder.set_text("$PROJECT_DIR$/backend")
        dialog.environment.get_buffer().set_text("DB=test")
        dialog.save()
        config = self.saved_file("fast")
        self.assertEqual((config.type, config.factory), (runconfig.TESTS_TYPE, runconfig.TESTS_FACTORY))
        self.assertEqual(config.options, {"RUNNER": "pytest", "PARAMETERS": "-k fast",
                                          "WORKING_DIRECTORY": "$PROJECT_DIR$/backend"})
        self.assertEqual(config.envs, {"DB": "test"})
        self.assertEqual(dialog.kind().key, "tests")  # shown again as it was made
        self.assertEqual(dialog.field("RUNNER").get_text(), "pytest")
        self.assertFalse(dialog.kind_choice.get_sensitive())
        self.assertIn("It does not run now", dialog.message.get_text())  # the working folder does not exist yet

    def test_a_runner_that_is_not_in_the_list_is_kept_as_it_was_written(self):
        written = runconfig.parse('<configuration name="odd" type="OgmkdevTestsConfigurationType" factoryName="Unit tests">'
                                  '<option name="RUNNER" value="Zed test" /></configuration>')
        runconfig.save(written, runconfig.configuration_path(self.project, "odd"))
        dialog = self.open_dialog()
        dialog.list.select_row(dialog.list.get_row_at_index(0))
        self.assertEqual(dialog.field("RUNNER").get_text(), "Zed test")
        dialog.save()
        self.assertEqual(self.saved_file("odd").option("RUNNER"), "Zed test")
        dialog.new_configuration("tests")  # the next one has the runners there are, and not the one before
        self.assertEqual(dialog.field("RUNNER").get_text(), "PHPUnit")
        model = dialog.field("RUNNER").get_model()
        self.assertNotIn("Zed test", [model.get_string(number) for number in range(model.get_n_items())])

    def test_a_debugger_that_is_not_installed_is_said_when_the_configuration_is_saved(self):
        dialog = self.open_dialog()
        dialog.choose("gdb")
        dialog.name.set_text("app")
        dialog.field("PROGRAM").set_text("build/app")
        dialog.field("DEBUGGER").set_text("no-such-debugger-xyz")
        dialog.save()
        self.assertTrue(os.path.isfile(runconfig.configuration_path(self.project, "app")))
        self.assertIn("It cannot be debugged on this computer", dialog.message.get_text())
        self.assertIn("no-such-debugger-xyz was not found", dialog.message.get_text())


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class RunMenuTests(FrameTestCase):
    def test_the_run_menu_creates_a_configuration_and_the_run_tab_selects_it(self):
        frame = self.frame()
        dialog = frame.edit_run_configurations()
        self.addCleanup(dialog.destroy)
        dialog.name.set_text("serve")
        dialog.field("SCRIPT_TEXT").set_text("php -S localhost:8000")
        dialog.save()
        model, iterator = frame.run_view.get_selection().get_selected()
        self.assertIsNotNone(iterator)
        self.assertEqual(model[iterator][0], "serve")
        self.assertEqual(len(frame.run_store), 1)

    def test_the_run_tab_runs_or_debugs_and_a_shell_script_says_it_has_no_debugger(self):
        frame = self.frame()
        dialog = frame.edit_run_configurations()
        self.addCleanup(dialog.destroy)
        dialog.name.set_text("serve")
        dialog.field("SCRIPT_TEXT").set_text("php -S localhost:8000")
        dialog.save()
        labels = []
        button = frame.run_box.get_first_child().get_first_child()
        while button is not None:
            labels.append(button.get_label())
            button = button.get_next_sibling()
        self.assertEqual(labels, ["Run", "Debug", "Stop", "Refresh"])
        frame.debug_selected()
        self.assertIn("Shell script configurations cannot be debugged", frame.status.get_text())
        self.assertIn("Run > Edit Run Configurations", frame.status.get_text())
        self.assertIsNone(frame._debugger)

    def test_importing_a_kdevelop_project_opens_its_folder_with_the_run_configurations(self):
        from gi.repository import Gio

        class Chooser:  # what the file chooser answers: the chosen file
            def __init__(self, path):
                self.path = path

            def get_file(self):
                return Gio.File.new_for_path(self.path)

        frame = self.frame()
        kdevelop = os.path.join(self._directory.name, "imported")
        os.makedirs(kdevelop)
        app = os.path.join(kdevelop, "app")
        with open(app, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\n")
        project = os.path.join(kdevelop, "imported.kdev4")
        with open(project, "w", encoding="utf-8") as handle:
            handle.write("[Project]\nName=imported\nManager=KDevCustomBuildSystem\n\n"
                         "[Launch Configurations]\nConfigurations=Launch Configuration 0\n\n"
                         "[Launch Configurations][Launch Configuration 0]\nName=Run app\n"
                         "Type=nativeAppConfigType\n\n"
                         f"[Launch Configurations][Launch Configuration 0][Data]\nExecutable=file://{app}\n")
        frame._on_kdevelop_chosen(Chooser(project), Gtk.ResponseType.ACCEPT)
        self.assertEqual(frame.folder, os.path.abspath(kdevelop))
        self.assertEqual([row[0] for row in frame.run_store], ["Run app"])
        self.assertIn("1 run configuration(s)", frame.status.get_text())


if __name__ == "__main__":
    unittest.main()
