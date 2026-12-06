"""The engines that the debug configurations start, without a window: what GDB and XDebug are given (program, arguments, folder,
environment, the debugger and PHP that the configuration names) and what a configuration that cannot start says before
anything runs."""

import os
import shutil
import socket
import stat
import subprocess
import tempfile
import unittest

from ogmkdev import runconfig as RC
from ogmkdev.debug import Exited, GdbMiDebugger, Output, XdebugDebugger, launch
from ogmkdev.outcome import Failure


def make_executable(path: str, text: str = "#!/bin/sh\n") -> str:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.project = os.path.realpath(self._directory.name)
        os.makedirs(os.path.join(self.project, "build"))
        self.program = make_executable(os.path.join(self.project, "build", "app"))
        self.script = os.path.join(self.project, "run.php")
        with open(self.script, "w", encoding="utf-8") as handle:
            handle.write("<?php\n")
        self.fake_gdb = make_executable(os.path.join(self.project, "fake-gdb"))
        self.fake_php = make_executable(os.path.join(self.project, "fake-php"))

    def gdb_config(self, **options):
        config = RC.RunConfiguration(name="app", type=RC.GDB_TYPE, factory=RC.GDB_FACTORY)
        config.options.update({"PROGRAM": "$PROJECT_DIR$/build/app", **options})
        return config

    def xdebug_config(self, **options):
        config = RC.RunConfiguration(name="cli", type=RC.XDEBUG_TYPE, factory=RC.XDEBUG_FACTORY)
        config.options.update({"SCRIPT_NAME": "$PROJECT_DIR$/run.php", "INTERPRETER": self.fake_php, **options})
        return config


class GdbEngineTests(EngineTestCase):
    def test_gdb_gets_the_program_its_arguments_its_folder_and_the_environment(self):
        config = self.gdb_config(ARGUMENTS='--name "two words" $PROJECT_DIR$/data', DEBUGGER=self.fake_gdb,
                                 WORKING_DIRECTORY="$PROJECT_DIR$/build")
        config.envs["OGMKDEV_PROBE"] = "$PROJECT_DIR$/x"
        debugger, process = launch.gdb_engine(config, self.project)
        self.assertIsInstance(debugger, GdbMiDebugger)
        self.assertIsNone(process)
        self.assertEqual(debugger.program, self.program)
        self.assertEqual(debugger.args, ["--name", "two words", f"{self.project}/data"])
        self.assertEqual(debugger.cwd, os.path.join(self.project, "build"))
        self.assertEqual(debugger.gdb, self.fake_gdb)
        self.assertEqual(debugger.env["OGMKDEV_PROBE"], f"{self.project}/x")
        self.assertEqual(debugger.env["PATH"], os.environ["PATH"])

    def test_a_program_that_is_not_absolute_is_in_the_project_folder(self):
        config = self.gdb_config(PROGRAM="build/app", DEBUGGER=self.fake_gdb)
        debugger, _ = launch.gdb_engine(config, self.project)
        self.assertEqual(debugger.program, self.program)

    def test_without_a_debugger_in_the_configuration_it_is_gdb(self):
        self.assertEqual(launch.debugger_program(self.gdb_config(), self.project), RC.DEFAULT_GDB)
        self.assertEqual(launch.debugger_program(self.gdb_config(DEBUGGER="$PROJECT_DIR$/fake-gdb"), self.project),
                         self.fake_gdb)

    def test_a_configuration_that_cannot_start_says_why_before_anything_runs(self):
        cases = (
            (self.gdb_config(PROGRAM=""), "the program is empty"),
            (self.gdb_config(PROGRAM="$PROJECT_DIR$/build/missing", DEBUGGER=self.fake_gdb), "does not exist"),
            (self.gdb_config(DEBUGGER="no-such-debugger-xyz"), "no-such-debugger-xyz was not found"),
            (self.gdb_config(DEBUGGER=self.fake_gdb, ARGUMENTS='"unclosed'), "no command line"),
        )
        for config, text in cases:
            made = launch.gdb_engine(config, self.project)
            self.assertIsInstance(made, Failure, text)
            self.assertIn(text, str(made))
            self.assertIn("app:", str(made))


class XdebugEngineTests(EngineTestCase):
    def tearDown(self):
        for debugger in getattr(self, "_listeners", []):
            debugger.stop()

    def engine(self, config):
        made = launch.xdebug_engine(config, self.project)
        if not isinstance(made, Failure):
            self._listeners = getattr(self, "_listeners", []) + [made[0]]
        return made

    def test_php_gets_the_script_its_arguments_the_port_of_the_listener_its_folder_and_the_environment(self):
        config = self.xdebug_config(PARAMETERS="cache:clear --env=dev", WORKING_DIRECTORY="$PROJECT_DIR$/build")
        config.envs["APP_ENV"] = "dev"
        debugger, process = self.engine(config)
        self.assertIsInstance(debugger, XdebugDebugger)
        self.assertGreater(debugger.port, 0)  # a port of 0 is a free one, and the process is told which
        self.assertEqual(process.argv[0], self.fake_php)
        self.assertIn(f"xdebug.client_port={debugger.port}", process.argv)
        self.assertIn("xdebug.mode=debug", process.argv)
        self.assertEqual(process.argv[-3:], [self.script, "cache:clear", "--env=dev"])
        self.assertEqual(process.cwd, os.path.join(self.project, "build"))
        self.assertEqual(process.env["APP_ENV"], "dev")

    def test_without_a_php_in_the_configuration_it_is_php(self):
        config = self.xdebug_config()
        del config.options["INTERPRETER"]
        self.assertEqual(launch.debugger_program(config, self.project), RC.DEFAULT_PHP)

    def test_the_port_of_the_configuration_is_the_port_of_the_listener(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free = probe.getsockname()[1]
        debugger, process = self.engine(self.xdebug_config(PORT=str(free)))
        self.assertEqual(debugger.port, free)
        self.assertIn(f"xdebug.client_port={free}", process.argv)

    def test_a_configuration_that_cannot_start_says_why_before_anything_runs(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen(1)
            busy = str(taken.getsockname()[1])
            cases = (
                (self.xdebug_config(SCRIPT_NAME=""), "the script is empty"),
                (self.xdebug_config(SCRIPT_NAME="$PROJECT_DIR$/missing.php"), "does not exist"),
                (self.xdebug_config(INTERPRETER="no-such-php-xyz"), "no-such-php-xyz was not found"),
                (self.xdebug_config(PARAMETERS="'unclosed"), "no command line"),
                (self.xdebug_config(PORT="abc"), "the port is 'abc'"),
                (self.xdebug_config(PORT="70000"), "the port is '70000'"),
                (self.xdebug_config(PORT=busy), "cannot listen on port"),
            )
            for config, text in cases:
                made = self.engine(config)
                self.assertIsInstance(made, Failure, text)
                self.assertIn(text, str(made))
                self.assertIn("cli:", str(made))


class EngineTests(EngineTestCase):
    def test_the_engine_is_the_one_of_the_type(self):
        gdb = launch.engine(self.gdb_config(DEBUGGER=self.fake_gdb), self.project)
        self.assertIsInstance(gdb[0], GdbMiDebugger)
        xdebug = launch.engine(self.xdebug_config(), self.project)
        self.addCleanup(xdebug[0].stop)
        self.assertIsInstance(xdebug[0], XdebugDebugger)

    def test_a_configuration_that_is_run_only_says_which_ones_are_debugged(self):
        shell = RC.shell_configuration("tests", "make test")
        refused = launch.engine(shell, self.project)
        self.assertIsInstance(refused, Failure)
        self.assertIn("Shell script configurations cannot be debugged: they are run only", str(refused))
        self.assertIn("GDB", str(refused))
        self.assertIn("XDebug", str(refused))
        other = launch.engine(RC.RunConfiguration(name="x", type="PhpLocalRunConfigurationType", factory=""), self.project)
        self.assertIn("the type PhpLocalRunConfigurationType cannot be debugged", str(other))

    def test_a_debugger_that_is_not_installed_is_reported_for_the_dialog(self):
        self.assertEqual(launch.missing_debugger(self.gdb_config(DEBUGGER=self.fake_gdb), self.project), "")
        self.assertIn("was not found", launch.missing_debugger(self.gdb_config(DEBUGGER="no-such-xyz"), self.project))
        self.assertEqual(launch.missing_debugger(RC.shell_configuration("x", "true"), self.project), "")


@unittest.skipUnless(shutil.which("gdb") and shutil.which("gcc"), "gdb and gcc are required")
class GdbProgramTests(unittest.TestCase):
    def test_the_program_runs_with_the_arguments_the_folder_and_the_variables_of_the_configuration(self):
        source = ('#include <stdio.h>\n#include <stdlib.h>\n#include <unistd.h>\n'
                  'int main(int argc, char **argv) {\n'
                  '    char cwd[512];\n    getcwd(cwd, sizeof cwd);\n'
                  '    printf("probe=%s arg=%s cwd=%s\\n", getenv("OGMKDEV_PROBE"), argc > 1 ? argv[1] : "-", cwd);\n'
                  '    return 0;\n}\n')
        with tempfile.TemporaryDirectory() as directory:
            project = os.path.realpath(directory)
            os.makedirs(os.path.join(project, "work"))
            with open(os.path.join(project, "probe.c"), "w", encoding="utf-8") as handle:
                handle.write(source)
            subprocess.run(["gcc", "-g", "-O0", "-o", os.path.join(project, "probe"), os.path.join(project, "probe.c")],
                           check=True)
            config = RC.configuration(RC.GDB, "probe", {"PROGRAM": "$PROJECT_DIR$/probe", "ARGUMENTS": "from-config"},
                                      "$PROJECT_DIR$/work", {"OGMKDEV_PROBE": "set-by-config"})
            debugger, _ = launch.gdb_engine(config, project)
            events = []
            debugger.on_event(events.append)
            debugger.start()
            try:
                debugger.run()
                done = debugger.wait_event(lambda event: isinstance(event, Exited), 30)
                self.assertEqual(done.code, 0)
            finally:
                debugger.stop()
            output = "".join(event.text for event in events if isinstance(event, Output))
            self.assertIn(f"probe=set-by-config arg=from-config cwd={project}/work", output)


if __name__ == "__main__":
    unittest.main()
