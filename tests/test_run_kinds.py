"""The kinds of run configuration of the Run Configurations dialog, without GTK: the debugger a kind names, what a form makes of
each kind, what a form that is no configuration says, and what the process of a configuration gets (its folder, its variables,
the project folder in its arguments)."""

import os
import tempfile
import unittest

from ogmkdev import runconfig as RC
from ogmkdev import testing
from ogmkdev.jetbrains import RUNNABLE_TYPES
from ogmkdev.outcome import Failure


class KindsTests(unittest.TestCase):
    def test_every_kind_is_a_type_that_the_ide_runs_and_is_one_kind(self):
        for kind in RC.KINDS:
            self.assertIn(kind.type, RUNNABLE_TYPES, kind.key)
        for attribute in ("key", "type", "label"):
            values = [getattr(kind, attribute) for kind in RC.KINDS]
            self.assertEqual(len(values), len(set(values)), attribute)

    def test_the_type_of_a_new_configuration_names_its_debugger(self):
        self.assertEqual([kind.label for kind in RC.KINDS],
                         ["Shell script (no debugger)", "Python script (no debugger)", "Native program (GDB)",
                          "PHP script (XDebug)", "Unit tests (no debugger)"])
        self.assertEqual({kind.key for kind in RC.KINDS if kind.debuggable}, {"gdb", "xdebug"})

    def test_a_kind_has_each_option_once_and_asks_for_the_first_of_them(self):
        for kind in RC.KINDS:
            options = [line.option for line in kind.fields]
            self.assertEqual(len(options), len(set(options)), kind.key)
            self.assertTrue(kind.fields[0].required, kind.key)

    def test_a_configuration_is_of_the_kind_of_its_type(self):
        for kind in RC.KINDS:
            config = RC.RunConfiguration(name="x", type=kind.type, factory=kind.factory)
            self.assertIs(RC.kind_of(config), kind)
        self.assertIsNone(RC.kind_of(RC.RunConfiguration(name="x", type="PhpLocalRunConfigurationType", factory="")))


class FormTests(unittest.TestCase):
    def test_a_python_script_runs_with_the_interpreter_the_form_names(self):
        config = RC.configuration(RC.PYTHON, "app", {"SCRIPT_NAME": " main.py ", "PARAMETERS": "-v --fast",
                                                    "SDK_HOME": "pypy3"}, "$PROJECT_DIR$/src", {"MODE": "dev"})
        self.assertEqual((config.type, config.factory), (RC.PYTHON_TYPE, RC.PYTHON_FACTORY))
        spec = config.to_process("/work/app")
        self.assertEqual(spec.argv, ["pypy3", "main.py", "-v", "--fast"])
        self.assertEqual(spec.cwd, "/work/app/src")
        self.assertEqual(spec.env["MODE"], "dev")

    def test_a_native_program_has_its_program_arguments_and_debugger(self):
        config = RC.configuration(RC.GDB, "app", {"PROGRAM": "$PROJECT_DIR$/build/app", "ARGUMENTS": "--size 3",
                                                 "DEBUGGER": "gdb-multiarch"}, "$PROJECT_DIR$/build")
        self.assertEqual((config.type, config.factory), (RC.GDB_TYPE, RC.GDB_FACTORY))
        self.assertEqual(config.options, {"PROGRAM": "$PROJECT_DIR$/build/app", "ARGUMENTS": "--size 3",
                                          "DEBUGGER": "gdb-multiarch", "WORKING_DIRECTORY": "$PROJECT_DIR$/build"})

    def test_a_php_script_has_its_script_arguments_php_and_port(self):
        config = RC.configuration(RC.XDEBUG, "cli", {"SCRIPT_NAME": "bin/console", "PARAMETERS": "cache:clear",
                                                    "INTERPRETER": "php8.3", "PORT": " 9003 "})
        self.assertEqual((config.type, config.factory), (RC.XDEBUG_TYPE, RC.XDEBUG_FACTORY))
        self.assertEqual(config.options, {"SCRIPT_NAME": "bin/console", "PARAMETERS": "cache:clear",
                                          "INTERPRETER": "php8.3", "PORT": "9003",
                                          "WORKING_DIRECTORY": RC.DEFAULT_WORKING_DIRECTORY})

    def test_unit_tests_name_a_runner_from_the_runners_there_are(self):
        config = RC.configuration(RC.TESTS, "unit", {"RUNNER": "pytest", "PARAMETERS": "-k fast"},
                                  "$PROJECT_DIR$/backend", {"DB": "test"})
        self.assertEqual((config.type, config.factory), (RC.TESTS_TYPE, RC.TESTS_FACTORY))
        self.assertEqual(config.options, {"RUNNER": "pytest", "PARAMETERS": "-k fast",
                                          "WORKING_DIRECTORY": "$PROJECT_DIR$/backend"})
        runner = RC.TESTS.fields[0]
        self.assertEqual(runner.choices, testing.RUNNER_NAMES)
        self.assertIn("PHPUnit", runner.choices)
        self.assertEqual(RC.configuration(RC.TESTS, "x", {}).__class__, Failure)

    def test_a_line_that_is_empty_is_not_written_and_is_taken_out_when_it_was_there(self):
        config = RC.configuration(RC.GDB, "app", {"PROGRAM": "app", "DEBUGGER": "", "ARGUMENTS": "  "})
        self.assertEqual(config.options, {"PROGRAM": "app", "WORKING_DIRECTORY": RC.DEFAULT_WORKING_DIRECTORY})
        again = RC.configuration(RC.GDB, "app", {"PROGRAM": "app", "ARGUMENTS": "-x", "DEBUGGER": "gdb-multiarch"})
        edited = RC.configuration(RC.GDB, "app", {"PROGRAM": "app"}, base=again)
        self.assertNotIn("ARGUMENTS", edited.options)
        self.assertNotIn("DEBUGGER", edited.options)

    def test_a_required_line_that_is_empty_says_which(self):
        for kind, text in ((RC.SHELL, "The command is empty."), (RC.PYTHON, "The script is empty."),
                           (RC.GDB, "The program is empty."), (RC.XDEBUG, "The script is empty."),
                           (RC.TESTS, "The runner is empty.")):
            refused = RC.configuration(kind, "x", {})
            self.assertIsInstance(refused, Failure, kind.key)
            self.assertEqual(str(refused), text)

    def test_the_port_is_a_number_from_0_to_65535_or_empty(self):
        for good in ("", "0", "9003", "65535", " 80 "):
            made = RC.configuration(RC.XDEBUG, "x", {"SCRIPT_NAME": "a.php", "PORT": good})
            self.assertNotIsInstance(made, Failure, good)
        for bad in ("abc", "65536", "-1", "9 003", "9003.5", "²"):
            refused = RC.configuration(RC.XDEBUG, "x", {"SCRIPT_NAME": "a.php", "PORT": bad})
            self.assertIsInstance(refused, Failure, bad)
            self.assertIn("port", str(refused))

    def test_editing_keeps_the_options_and_elements_the_form_does_not_show(self):
        xml = ('<component name="ProjectRunConfigurationManager"><configuration name="app" type="PythonConfigurationType" '
               'factoryName="Python"><option name="SCRIPT_NAME" value="old.py" />'
               '<option name="INTERPRETER_OPTIONS" value="-O" /><custom_tool name="kept" /></configuration></component>')
        edited = RC.configuration(RC.PYTHON, "app", {"SCRIPT_NAME": "new.py"}, base=RC.parse(xml))
        self.assertEqual(edited.option("SCRIPT_NAME"), "new.py")
        self.assertEqual(edited.option("INTERPRETER_OPTIONS"), "-O")
        self.assertIn('<custom_tool name="kept" />', RC.dumps(edited))

    def test_every_kind_is_saved_and_read_back_as_its_kind(self):
        forms = {"shell": {"SCRIPT_TEXT": "make test", "PARAMETERS": "-j4"},
                 "python": {"SCRIPT_NAME": "main.py", "SDK_HOME": "python3"},
                 "gdb": {"PROGRAM": "build/app", "ARGUMENTS": "-x", "DEBUGGER": "gdb"},
                 "xdebug": {"SCRIPT_NAME": "run.php", "PORT": "0", "INTERPRETER": "php"},
                 "tests": {"RUNNER": "pytest", "PARAMETERS": "-k slow"}}
        with tempfile.TemporaryDirectory() as project:
            for kind in RC.KINDS:
                config = RC.configuration(kind, kind.key, forms[kind.key], envs={"A": "1"})
                path = RC.configuration_path(project, kind.key)
                RC.save(config, path)
                loaded = RC.load(path)
                self.assertIs(RC.kind_of(loaded), kind)
                self.assertEqual(loaded.options, config.options)
                self.assertEqual(loaded.envs, {"A": "1"})
            self.assertEqual([found.name for found in RC.discover(project)], ["gdb", "python", "shell", "tests", "xdebug"])


class ProcessTests(unittest.TestCase):
    def test_the_environment_is_that_of_this_program_with_the_variables_of_the_configuration_over_it(self):
        config = RC.configuration(RC.SHELL, "x", {"SCRIPT_TEXT": "env"}, envs={"HOME": "$PROJECT_DIR$/home", "OGMKDEV_X": "1"})
        env = config.environment("/work/app")
        self.assertEqual(env["HOME"], "/work/app/home")
        self.assertEqual(env["OGMKDEV_X"], "1")
        self.assertEqual(env["PATH"], os.environ["PATH"])

    def test_the_working_folder_is_the_project_folder_unless_the_configuration_names_one(self):
        config = RC.RunConfiguration(name="x", type=RC.SHELL_TYPE, factory="")
        self.assertEqual(config.working_directory("/work/app"), "/work/app")
        config.set_option("WORKING_DIRECTORY", "$PROJECT_DIR$/sub")
        self.assertEqual(config.working_directory("/work/app"), "/work/app/sub")

    def test_the_project_folder_in_the_arguments_is_the_project_folder(self):
        config = RC.configuration(RC.PYTHON, "x", {"SCRIPT_NAME": "main.py", "PARAMETERS": "--data $PROJECT_DIR$/data"})
        self.assertEqual(config.to_process("/work/app").argv, ["python3", "main.py", "--data", "/work/app/data"])


if __name__ == "__main__":
    unittest.main()
