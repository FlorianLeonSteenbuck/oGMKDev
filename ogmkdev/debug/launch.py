"""The engines of the debug configurations: what a run configuration of the type GDB or XDebug starts. The frame debugs with what is
made here, and the tests do without a window.

GDB starts the program itself (``gdb --args program``). XDebug is the other way round: the IDE listens, and the script is started with
the port of the listener in its settings, so an engine comes with the process to start first. Whatever cannot start is a Failure that
says which configuration and why, before anything runs: a program that does not exist, a debugger that is not installed, a port that
is no port.
"""

from __future__ import annotations

import os
import shlex
import shutil
from typing import Optional, Tuple, Union

from ..outcome import Failure, failed
from ..runconfig import (DEFAULT_GDB, DEFAULT_PHP, GDB_TYPE, MAX_PORT, XDEBUG_TYPE, ProcessSpec,
                         RunConfiguration, kind_of)
from .base import Debugger
from .dbgp import XdebugDebugger
from .gdb_mi import GdbMiDebugger

Engine = Tuple[Debugger, Optional[ProcessSpec]]   # the engine, and the process to start before it is asked for anything


def debugger_program(config: RunConfiguration, project_dir: str) -> str:
    """The program that debugs a configuration: the debugger of a GDB configuration, the PHP of an XDebug configuration (its
    xdebug extension is the debugger). Empty for a configuration of another type."""
    if config.type == GDB_TYPE:
        return config.expanded("DEBUGGER", project_dir, DEFAULT_GDB)
    if config.type == XDEBUG_TYPE:
        return config.expanded("INTERPRETER", project_dir, DEFAULT_PHP)
    return ""


def missing_debugger(config: RunConfiguration, project_dir: str) -> str:
    """Why the debugger of a configuration cannot start on this computer: it is not installed. Empty when it can, and for a
    configuration that has no debugger."""
    program = debugger_program(config, project_dir)
    if program and shutil.which(program) is None:
        return f"{program} was not found: install it, or name another in the configuration"
    return ""


def engine(config: RunConfiguration, project_dir: str) -> Union[Engine, Failure]:
    """The engine for a configuration of the type GDB or XDebug."""
    if config.type == GDB_TYPE:
        return gdb_engine(config, project_dir)
    if config.type == XDEBUG_TYPE:
        return xdebug_engine(config, project_dir)
    kind = kind_of(config)
    what = f"{kind.title} configurations cannot be debugged: they are run only" if kind is not None \
        else f"the type {config.type} cannot be debugged"
    return failed(f"{config.name}: {what}. A native program is debugged with GDB and a PHP script with XDebug: "
                  f"make one in Run > Edit Run Configurations...")


def _arguments(config: RunConfiguration, key: str, project_dir: str) -> Union[list, Failure]:
    try:
        return shlex.split(config.expanded(key, project_dir))
    except ValueError as error:
        return failed(f"{config.name}: the arguments are no command line: {error}")


def _file(config: RunConfiguration, key: str, what: str, project_dir: str) -> Union[str, Failure]:
    """The path that an option names, in the project folder when it is relative, or why there is no such file."""
    named = config.expanded(key, project_dir)
    if not named:
        return failed(f"{config.name}: the {what} is empty")
    path = os.path.join(project_dir, named)
    if not os.path.isfile(path):
        return failed(f"{config.name}: the {what} {path} does not exist")
    return path


def gdb_engine(config: RunConfiguration, project_dir: str) -> Union[Engine, Failure]:
    program = _file(config, "PROGRAM", "program", project_dir)
    if isinstance(program, Failure):
        return program
    arguments = _arguments(config, "ARGUMENTS", project_dir)
    if isinstance(arguments, Failure):
        return arguments
    missing = missing_debugger(config, project_dir)
    if missing:
        return failed(f"{config.name}: {missing}")
    return GdbMiDebugger(program, arguments, config.working_directory(project_dir),
                         gdb=debugger_program(config, project_dir), env=config.environment(project_dir)), None


def xdebug_engine(config: RunConfiguration, project_dir: str) -> Union[Engine, Failure]:
    """The listener and the PHP process that connects to it. The listener is bound here: a port of 0 is a free one, and
    the process is told the port it got."""
    script = _file(config, "SCRIPT_NAME", "script", project_dir)
    if isinstance(script, Failure):
        return script
    arguments = _arguments(config, "PARAMETERS", project_dir)
    if isinstance(arguments, Failure):
        return arguments
    missing = missing_debugger(config, project_dir)
    if missing:
        return failed(f"{config.name}: {missing}")
    text = (config.option("PORT") or "0").strip()
    if not (text.isascii() and text.isdigit() and int(text) <= MAX_PORT):
        return failed(f"{config.name}: the port is {text!r}: a number from 0 to {MAX_PORT}")
    debugger = XdebugDebugger(port=int(text))
    try:
        port = debugger.listen()
    except OSError as error:
        return failed(f"{config.name}: cannot listen on port {text}: {error}")
    argv = [debugger_program(config, project_dir), "-d", "xdebug.mode=debug", "-d", "xdebug.start_with_request=yes",
            "-d", "xdebug.client_host=127.0.0.1", "-d", f"xdebug.client_port={port}", script, *arguments]
    return debugger, ProcessSpec(argv, config.working_directory(project_dir), config.environment(project_dir))
