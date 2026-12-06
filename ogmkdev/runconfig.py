"""JetBrains-compatible run and debug configurations (XML).

Files follow the layout JetBrains IDEs write for shared configurations::

    .run/<name>.run.xml
    .idea/runConfigurations/<name>.xml

    <component name="ProjectRunConfigurationManager">
      <configuration default="false" name="..." type="PythonConfigurationType"
                     factoryName="Python" nameIsGenerated="false">
        <option name="SCRIPT_NAME" value="..." />
        <envs><env name="K" value="V" /></envs>
        <method v="2" />
      </configuration>
    </component>

Known children (``option``, ``envs``, ``module``, ``method``, ``EXTENSION``) are
modelled; any other child element is kept verbatim and written back unchanged.
"""

from __future__ import annotations

import glob
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Tuple, Union

from .outcome import Failure, failed
from .testing import RUNNER_NAMES

COMPONENT_NAMES = ("ProjectRunConfigurationManager", "RunManager")
RUN_DIR = ".run"
IDEA_RUN_DIR = os.path.join(".idea", "runConfigurations")
KNOWN_CHILDREN = frozenset({"option", "envs", "module", "method", "EXTENSION"})

# Configuration types this IDE can execute. Types are JetBrains ids where they exist and
# ogmkdev ids otherwise; the values are what the run/debug code dispatches on.
PYTHON_TYPE = "PythonConfigurationType"
SHELL_TYPE = "ShConfigurationType"
GDB_TYPE = "OgmkdevGdbConfigurationType"
XDEBUG_TYPE = "OgmkdevXdebugConfigurationType"
TESTS_TYPE = "OgmkdevTestsConfigurationType"


class RunConfigError(ValueError):
    pass


@dataclass
class RunConfiguration:
    name: str
    type: str
    factory: str
    default: bool = False
    name_is_generated: bool = False
    options: Dict[str, str] = field(default_factory=dict)
    envs: Dict[str, str] = field(default_factory=dict)
    module: Optional[str] = None
    before_launch: List[Dict[str, str]] = field(default_factory=list)  # <method> options
    extensions: List[Dict[str, str]] = field(default_factory=list)     # <EXTENSION> attrs
    unknown: List[ET.Element] = field(default_factory=list)           # preserved verbatim
    source_path: Optional[str] = None

    def option(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return self.options.get(key, default)

    def set_option(self, key: str, value: str) -> None:
        self.options[key] = value

    def expanded(self, key: str, project_dir: str, default: str = "") -> str:
        """The text of an option, or ``default`` when it has none, with $PROJECT_DIR$ replaced by the project folder."""
        return _expand(self.option(key) or default, project_dir)

    def working_directory(self, project_dir: str) -> str:
        """The folder the program runs in: WORKING_DIRECTORY, the project folder when there is none."""
        return _expand(self.option("WORKING_DIRECTORY") or "$PROJECT_DIR$", project_dir)

    def variables(self, project_dir: str) -> Dict[str, str]:
        """The variables of the configuration, with $PROJECT_DIR$ replaced by the project folder."""
        return {key: _expand(value, project_dir) for key, value in self.envs.items()}

    def environment(self, project_dir: str) -> Dict[str, str]:
        """The environment of the program: that of this one, with the variables of the configuration over it."""
        return {**os.environ, **self.variables(project_dir)}

    def to_process(self, project_dir: str) -> "ProcessSpec":
        """Translate the configuration into an argv/cwd/env triple for supported types."""
        cwd = self.working_directory(project_dir)
        env = self.environment(project_dir)
        params = _split_args(self.expanded("PARAMETERS", project_dir))
        if self.type == PYTHON_TYPE:
            script = _expand(self.option("SCRIPT_NAME", "") or "", project_dir)
            if not script:
                raise RunConfigError(f"{self.name}: SCRIPT_NAME is empty")
            interpreter = _expand(self.option("SDK_HOME", "") or "python3", project_dir)
            interp_opts = _split_args(self.option("INTERPRETER_OPTIONS", "") or "")
            return ProcessSpec([interpreter, *interp_opts, script, *params], cwd, env)
        if self.type == SHELL_TYPE:
            script = _expand(self.option("SCRIPT_PATH", "") or "", project_dir)
            if script:
                return ProcessSpec(["/bin/sh", script, *params], cwd, env)
            text = self.option("SCRIPT_TEXT", "") or ""
            if not text.strip():
                raise RunConfigError(f"{self.name}: no script")
            return ProcessSpec(["/bin/sh", "-c", text, "sh", *params], cwd, env)
        raise RunConfigError(f"{self.name}: type {self.type} is not executable here")


@dataclass(frozen=True)
class ProcessSpec:
    argv: List[str]
    cwd: str
    env: Dict[str, str]


def _expand(value: str, project_dir: str) -> str:
    return value.replace("$PROJECT_DIR$", project_dir)


def _split_args(text: str) -> List[str]:
    import shlex
    return shlex.split(text) if text.strip() else []


def parse(xml_text: str, source_path: Optional[str] = None) -> RunConfiguration:
    root = ET.fromstring(xml_text)
    if root.tag == "component":
        if root.get("name") not in COMPONENT_NAMES:
            raise RunConfigError(f"unexpected component {root.get('name')!r}")
        configuration = root.find("configuration")
    elif root.tag == "configuration":
        configuration = root
    else:
        raise RunConfigError(f"unexpected root element {root.tag!r}")
    if configuration is None:
        raise RunConfigError("no <configuration> element")
    config = RunConfiguration(
        name=configuration.get("name", ""),
        type=configuration.get("type", ""),
        factory=configuration.get("factoryName", ""),
        default=configuration.get("default", "false") == "true",
        name_is_generated=configuration.get("nameIsGenerated", "false") == "true",
        source_path=source_path,
    )
    if not config.type:
        raise RunConfigError("configuration has no type")
    module = configuration.find("module")
    if module is not None:
        config.module = module.get("name")
    for child in configuration:
        if child.tag == "option":
            config.options[child.get("name", "")] = child.get("value", "")
        elif child.tag == "envs":
            for env in child.findall("env"):
                config.envs[env.get("name", "")] = env.get("value", "")
        elif child.tag == "method":
            for option in child.findall("option"):
                config.before_launch.append(dict(option.attrib))
        elif child.tag == "EXTENSION":
            config.extensions.append(dict(child.attrib))
        elif child.tag not in KNOWN_CHILDREN:
            config.unknown.append(child)
    return config


def dumps(config: RunConfiguration) -> str:
    component = ET.Element("component", {"name": "ProjectRunConfigurationManager"})
    attrs = {
        "default": "true" if config.default else "false",
        "name": config.name,
        "type": config.type,
        "factoryName": config.factory,
    }
    if config.name_is_generated:
        attrs["nameIsGenerated"] = "true"
    else:
        attrs["nameIsGenerated"] = "false"
    node = ET.SubElement(component, "configuration", attrs)
    if config.module:
        ET.SubElement(node, "module", {"name": config.module})
    for key, value in config.options.items():
        ET.SubElement(node, "option", {"name": key, "value": value})
    if config.envs:
        envs = ET.SubElement(node, "envs")
        for key, value in config.envs.items():
            ET.SubElement(envs, "env", {"name": key, "value": value})
    for extension in config.extensions:
        ET.SubElement(node, "EXTENSION", dict(extension))
    if config.before_launch:
        method = ET.SubElement(node, "method", {"v": "2"})
        for option in config.before_launch:
            ET.SubElement(method, "option", dict(option))
    for child in config.unknown:
        node.append(child)
    ET.indent(component, space="  ")
    return ET.tostring(component, encoding="unicode", xml_declaration=False) + "\n"


def save(config: RunConfiguration, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(dumps(config))
    config.source_path = path


def load(path: str) -> RunConfiguration:
    with open(path, encoding="utf-8") as handle:
        return parse(handle.read(), source_path=path)


def discover(project_dir: str) -> List[RunConfiguration]:
    """Read every shared run configuration of a project, skipping unreadable files."""
    configs: List[RunConfiguration] = []
    for directory, pattern in ((RUN_DIR, "*.run.xml"), (IDEA_RUN_DIR, "*.xml")):
        for path in sorted(glob.glob(os.path.join(project_dir, directory, pattern))):
            try:
                configs.append(load(path))
            except (RunConfigError, ET.ParseError, OSError):
                continue
    return configs


# ------------------------------------------------- the kinds of configuration (the Run Configurations dialog)

SHELL_FACTORY = "Shell Script"
PYTHON_FACTORY = "Python"
GDB_FACTORY = "GDB"
XDEBUG_FACTORY = "XDebug"
TESTS_FACTORY = "Unit tests"
RUN_SUFFIX = ".run.xml"
DEFAULT_WORKING_DIRECTORY = "$PROJECT_DIR$"
DEFAULT_GDB = "gdb"      # the debugger of a GDB configuration that names none
DEFAULT_PHP = "php"      # the PHP that runs the script of an XDebug configuration that names none
MAX_PORT = 65535


@dataclass(frozen=True)
class Field:
    """A line of the form of a kind of configuration: one of the options of the configuration."""
    option: str
    label: str
    hint: str = ""
    placeholder: str = ""   # what applies while the field is empty
    required: bool = False
    port: bool = False      # a TCP port: a number from 0 to 65535
    choices: Tuple[str, ...] = ()  # the values to choose from, when it is a choice and not a text


@dataclass(frozen=True)
class Kind:
    """What a new configuration can be. Its type is the debugger that starts it: the program of a shell script or a Python
    script is run only, a native program is debugged with GDB and a PHP script with XDebug. The fields are those of the form,
    besides the working folder and the environment that every kind has."""
    key: str
    title: str
    type: str
    factory: str
    debugger: str           # "GDB" or "XDebug"; "" for a kind that is run only
    about: str
    fields: Tuple[Field, ...]

    @property
    def label(self) -> str:
        """The title with the debugger, as the list of types of the dialog shows it."""
        return f"{self.title} ({self.debugger or 'no debugger'})"

    @property
    def debuggable(self) -> bool:
        return bool(self.debugger)


SHELL = Kind(
    "shell", "Shell script", SHELL_TYPE, SHELL_FACTORY, "",
    "Runs the command with /bin/sh. A shell script is run only: it has no debugger.",
    (Field("SCRIPT_TEXT", "Command", required=True),
     Field("PARAMETERS", "Arguments",
           hint='Passed to the command as $1, $2, ... Use "$@" in the command to pass them on, e.g. pytest "$@"')))
PYTHON = Kind(
    "python", "Python script", PYTHON_TYPE, PYTHON_FACTORY, "",
    "Runs the script with the interpreter. A Python script is run only: it has no debugger.",
    (Field("SCRIPT_NAME", "Script", hint="The file to run. $PROJECT_DIR$ is the project folder", required=True),
     Field("PARAMETERS", "Arguments", hint="Passed to the script"),
     Field("SDK_HOME", "Interpreter", placeholder="python3",
           hint="python3, python2, pypy3, ... or the path of an interpreter")))
GDB = Kind(
    "gdb", "Native program", GDB_TYPE, GDB_FACTORY, "GDB",
    "Debug starts the program under GDB. It stops at the breakpoints of the editors. Run does the same.",
    (Field("PROGRAM", "Program", required=True,
           hint="The program to debug, built with debugging information (gcc -g). $PROJECT_DIR$ is the project folder"),
     Field("ARGUMENTS", "Arguments", hint="Passed to the program"),
     Field("DEBUGGER", "Debugger", placeholder=DEFAULT_GDB,
           hint="The debugger to start: gdb, gdb-multiarch, rust-gdb, ... or the path of one")))
XDEBUG = Kind(
    "xdebug", "PHP script", XDEBUG_TYPE, XDEBUG_FACTORY, "XDebug",
    "Debug starts the script with PHP and XDebug. It stops at the breakpoints of the editors. Run does the same.",
    (Field("SCRIPT_NAME", "Script", required=True, hint="The PHP script to debug. $PROJECT_DIR$ is the project folder"),
     Field("PARAMETERS", "Arguments", hint="Passed to the script"),
     Field("INTERPRETER", "PHP", placeholder=DEFAULT_PHP,
           hint="php, php8.3, ... or the path of one. Its xdebug extension is the debugger"),
     Field("PORT", "Port", placeholder="0", port=True,
           hint="The port XDebug connects to. Empty or 0 is a free port: the script is told which")))

TESTS = Kind(
    "tests", "Unit tests", TESTS_TYPE, TESTS_FACTORY, "",
    "Runs the unit tests of the working folder with the runner, and shows the results in the Tests tab. It is run only: "
    "debug a PHPUnit run with a PHP script configuration whose script is vendor/bin/phpunit.",
    (Field("RUNNER", "Runner", required=True, choices=RUNNER_NAMES,
           hint="The runner of the unit tests. The working folder is searched for its tests, as the Tests tab does"),
     Field("PARAMETERS", "Arguments",
           hint="Added to the command of the runner: --filter NAME (PHPUnit), -k NAME (pytest, unittest), "
                "--test-name-pattern NAME (Node test), -run NAME (go test), NAME (cargo test), -Dtest=NAME (Maven), "
                "--tests NAME (Gradle)")))

KINDS: Tuple[Kind, ...] = (SHELL, PYTHON, GDB, XDEBUG, TESTS)


def kind_of(config: RunConfiguration) -> Optional[Kind]:
    """The kind of a configuration; None for one of a type that the dialog does not edit."""
    return next((kind for kind in KINDS if kind.type == config.type), None)


def configuration(kind: Kind, name: str, values: Mapping[str, str], working_directory: str = DEFAULT_WORKING_DIRECTORY,
                  envs: Optional[Dict[str, str]] = None,
                  base: Optional[RunConfiguration] = None) -> Union[RunConfiguration, Failure]:
    """The configuration of a kind from the lines of its form (the text of each option), or why the form is no configuration: a
    required line is empty or the port is no port. ``base`` is an existing configuration of the kind: its other options and
    elements stay as they are."""
    for line in kind.fields:
        text = values.get(line.option, "").strip()
        if line.required and not text:
            return failed(f"The {line.label.lower()} is empty.")
        if line.port and text and not (text.isascii() and text.isdigit() and int(text) <= MAX_PORT):
            return failed(f"The port is {text!r}: a number from 0 to {MAX_PORT}, or empty for a free port.")
    config = base if base is not None else RunConfiguration(name=name, type=kind.type, factory=kind.factory)
    return _fill(kind, config, values, working_directory, envs)


def _fill(kind: Kind, config: RunConfiguration, values: Mapping[str, str], working_directory: str,
          envs: Optional[Dict[str, str]]) -> RunConfiguration:
    for line in kind.fields:
        text = values.get(line.option, "").strip()
        if text:
            config.set_option(line.option, text)
        else:
            config.options.pop(line.option, None)
    config.set_option("WORKING_DIRECTORY", working_directory.strip() or DEFAULT_WORKING_DIRECTORY)
    config.envs = dict(envs or {})
    return config


def valid_name(name: str) -> Union[str, Failure]:
    """The name of a run configuration, or the reason it cannot name a file: the name is the file name."""
    text = name.strip()
    if not text:
        return failed("the name is empty")
    if "/" in text or "\\" in text or text.startswith("."):
        return failed(f"{text!r} cannot name a file: no slashes, and no leading dot")
    return text


def environment_from_text(text: str) -> Union[Dict[str, str], Failure]:
    """The variables of a text with one KEY=VALUE line each. Blank lines and lines starting with # are skipped."""
    values: Dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key.strip():
            return failed(f"line {number}: expected KEY=VALUE, got {line!r}")
        values[key.strip()] = value
    return values


def environment_text(envs: Dict[str, str]) -> str:
    """The variables as environment_from_text reads them: one KEY=VALUE line each."""
    return "\n".join(f"{key}={value}" for key, value in envs.items())


def reads_arguments(command: str) -> bool:
    """Whether a shell command reads the arguments of its configuration: $@, $*, $1 to $9 or a ${...} expansion."""
    return re.search(r"\$(?:[@*1-9]|\{)", command) is not None


def shell_configuration(name: str, command: str, arguments: str = "", working_directory: str = DEFAULT_WORKING_DIRECTORY,
                        envs: Optional[Dict[str, str]] = None,
                        base: Optional[RunConfiguration] = None) -> RunConfiguration:
    """A shell run configuration: the command is its script text, the arguments are its positional parameters. ``base``
    is an existing configuration; its other options and elements stay as they are."""
    config = base if base is not None else RunConfiguration(name=name, type=SHELL_TYPE, factory=SHELL_FACTORY)
    return _fill(SHELL, config, {"SCRIPT_TEXT": command, "PARAMETERS": arguments}, working_directory, envs)


def configuration_path(project_dir: str, name: str) -> str:
    """Where the configuration of this name is saved: .run/<name>.run.xml in the project folder."""
    return os.path.join(project_dir, RUN_DIR, name + RUN_SUFFIX)
