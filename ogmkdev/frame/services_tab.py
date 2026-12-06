"""The Services tab of the frame, and the services of the frame as the service manager has them.

The frame has several things that work on their own: the index build, the syntax colours of the editor, the watcher of the
folders, the process the Run tab started, a debug session, and the unit tests (a runner is a service of its own). Here each
one is adopted into ``manage.services``, so a person at the Services tab, a ``ctl`` line (``manage.services.ctl``) and an
extension all start, stop and ask them the same way. The tab asks the manager for the status of every service once a second
while it is shown. Nothing registers a listener, and no service announces a change.

The owners keep their ways: the index build is still made when it is first needed, the Run tab still starts its process in a
group of its own, and a test run still fills its row in the Tests tab. The units only reach those ways.
"""

from __future__ import annotations

import os
from typing import Dict, Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib  # noqa: E402

from .. import processes, runconfig, testing, theme  # noqa: E402
from ..kit import Failure  # noqa: E402
from .services_view import ServicesView  # noqa: E402
from .testview import COL_OBJECT, _summary  # noqa: E402

def _trough(ink: str) -> str:
    """The track of a bar: the text colour of the palette, seen through (the same 12 percent the frame's CSS gives its
    progress bars)."""
    return f"rgba({int(ink[1:3], 16)},{int(ink[3:5], 16)},{int(ink[5:7], 16)},0.12)"


REFRESH_MS = 1000  # how often the tab asks the manager while it is on top
FOLLOW_UP_MS = 250  # a click is answered again a moment later: a job ends at its next check, not at once


class ServicesMixin:
    """Window methods; uses ``manage``, ``folder``, ``mode``, ``status``, ``set_status``, ``add_tool``, ``show_tool`` and
    ``tool_on_top``, and the services of the other mixins (the index build, the Run tab, the debugger, the Tests tab)."""

    _services_source = 0
    _runner_units: Dict[str, testing.Runner]

    # ---------------------------------------------------------------------------------------------- the tab

    def _build_services_view(self) -> None:
        """The Services tab of the bottom panel. The services of the frame are adopted first, so its first rows are there."""
        self._runner_units = {}
        self._adopt_frame_services()
        self.services_view = ServicesView(self._service_action)
        self.add_tool("services", self.services_view)
        self._services_source = GLib.timeout_add(REFRESH_MS, self._services_tick)

    def show_services_view(self) -> None:
        """Tools > Show Services: the Services tab, with the unit tests of the folder found (each runner is a service) and
        the services as they are now."""
        self._adopt_runners(testing.find_runners(self.folder))
        self.refresh_services_view()
        self.show_tool("services")

    def refresh_services_view(self) -> None:
        colors = theme.palette(self.mode, self.scheme)
        self.services_view.look(self.mode == "dark", colors["accent"], _trough(colors["foreground"]))
        self.services_view.show(self.manage.services.status())

    def _services_tick(self) -> bool:
        if self.tool_on_top("services"):
            self.refresh_services_view()
        return True

    def _stop_services_timer(self) -> None:
        if self._services_source:
            GLib.source_remove(self._services_source)
            self._services_source = 0

    def _service_action(self, action: str, name: Optional[str]) -> None:
        """A button of the tab: the manager does it, the status line says what came of it, and the table shows the result.
        What the owner of a service says on the status line (the index build, the Run tab) is more than the manager's
        answer, so it stays; a refusal is always said."""
        services = self.manage.services
        if action == "stop-all":
            stopped = services.stop_all()
            self.set_status("stopped: " + ", ".join(stopped) if stopped else "no service is running")
        else:
            before = self.status.get_text()
            answer = {"start": services.start, "stop": services.stop, "restart": services.restart}[action](name)
            if isinstance(answer, Failure) or self.status.get_text() == before:
                self.set_status(str(answer) if isinstance(answer, Failure) else f"{name}: {answer}")
        self.refresh_services_view()
        GLib.timeout_add(FOLLOW_UP_MS, self._follow_up)

    def _follow_up(self) -> bool:
        if self._services_source:  # the frame is not closing
            self.refresh_services_view()
        return False

    # ------------------------------------------------------------------------------------ what the frame adopts

    def _adopt_frame_services(self) -> None:
        services = self.manage.services
        services.adopt_job(
            "index", lambda: getattr(self, "_index_builder", None), group="Analysis",
            description="Reads the files of the project folders into the index of symbols and references, in a thread of "
                        "its own",
            start=lambda *_args: self.refresh_index(), stop=self.stop_indexing)
        services.adopt_job(
            "syntax", lambda: getattr(self, "_syntax_service", None), group="Editor",
            description="Computes the syntax colours of the file in the editor, in a thread of its own; the editor asks "
                        "for them when the file changes",
            startable=False, stoppable=False)
        services.adopt(
            "watch", kind="adopted", group="Analysis",
            description="Watches the project folders for files that are created, changed, deleted or renamed; a change "
                        "starts an index build a moment later",
            state=lambda: "running" if self._watched() else "idle",
            detail=lambda: f"{self._watched()} folder(s) watched" if self._watched() else "")
        services.adopt(
            "run", kind="process", group="Run",
            description="The process the Run tab started, with everything it started (its process group)",
            state=self._run_state, detail=self._run_detail, start=self._start_run_service, stop=self._stop_run_service)
        services.adopt(
            "debug", kind="process", group="Run",
            description="The debug session of a GDB or XDebug configuration",
            state=lambda: "running" if self._debugger is not None else "idle",
            detail=lambda: f"debugging {self._debug_name}" if self._debugger is not None and self._debug_name else "",
            start=self._start_debug_service, stop=self.stop_debugging)

    def _watched(self) -> int:
        return len(getattr(self, "_monitors", None) or {})

    # -------------------------------------------------------------------------------------------------- run

    def _run_state(self) -> str:
        """Running while a process of the service the Run tab started runs; a process that ended by itself with an error is
        failed, one that was ended by a signal (Stop) is stopped."""
        if self._service_running():
            return "running"
        process = getattr(self, "_process", None)
        code = process.poll() if process is not None else None
        if code is None:
            return "idle"
        return "stopped" if code < 0 else ("failed" if code else "idle")

    def _run_detail(self) -> str:
        process = getattr(self, "_process", None)
        if process is None:
            return ""
        name = getattr(self, "_process_name", "") or "process"
        if self._service_running():
            return f"{name}: process {process.pid}, {len(processes.group_members(process.pid))} in its group"
        code = process.poll()
        if code is None:
            return name
        return f"{name}: ended by signal {-code}" if code < 0 else f"{name}: ended with code {code}"

    def _start_run_service(self, *names: str) -> None:
        """Starts the run configuration with the name (the selected one without a name) as the Run tab does."""
        if self._debugger is not None:
            raise RuntimeError("a debug session runs: stop it first")
        if names:
            self._select_run_configuration(names[0])
        config = self._selected_run_config()
        if config is not None and config.type == runconfig.TESTS_TYPE:  # its runners are services of their own
            if not self.run_tests_configuration(config):
                raise RuntimeError(self.status.get_text())
            return
        before = self._process
        self.run_selected()
        if self._process is before:  # the Run tab says why on its status line
            raise RuntimeError(self.status.get_text())

    def _stop_run_service(self) -> None:
        if not processes.terminate_group(self._process.pid):
            raise RuntimeError("the process did not end")
        self.set_status("process terminated")

    def _select_run_configuration(self, name: str) -> None:
        for row in self.run_store:
            if row[0] == name:
                self.run_view.get_selection().select_iter(row.iter)
                return
        raise RuntimeError(f"there is no run configuration {name!r}")

    # ------------------------------------------------------------------------------------------------- debug

    def _start_debug_service(self, *names: str) -> None:
        """Starts a debug session for the run configuration with the name (the selected one without a name)."""
        if names:
            self._select_run_configuration(names[0])
        before = self._debugger
        self.debug_selected()
        if self._debugger is before:  # the debugger says why on the status line
            raise RuntimeError(self.status.get_text())

    # ------------------------------------------------------------------------------------------------ tests

    def _adopt_runners(self, runners, replace: bool = True) -> None:
        """Every unit test runner of the folder is a service of its own, ``tests:NAME``, and so is every runner of a run
        configuration. The services of runners of the folder that are gone leave (``replace`` false: none does); a runner that
        is there again is the one found now (its arguments may have changed)."""
        found = {f"tests:{runner.name}": runner for runner in runners}
        services = self.manage.services
        for name in [name for name, runner in self._runner_units.items()
                     if replace and name not in found and not runner.configured]:
            services.remove(name)
            del self._runner_units[name]
        for name, runner in found.items():
            self._runner_units[name] = runner
            if name not in services:
                self._adopt_runner(name, runner)

    def _adopt_runner(self, name: str, runner: testing.Runner) -> None:
        def current() -> testing.Runner:
            return self._runner_units[name]

        self.manage.services.adopt(
            name, kind="job", group="Tests",
            description=f"{runner.name}: runs the unit tests in {os.path.basename(runner.folder) or runner.folder} in a "
                        f"process group of its own and reads what they report",
            state=lambda: "running" if self._tests_services().busy(current()) else "idle",
            detail=lambda: self._runner_detail(current()),
            start=lambda *_args: self._start_runner_service(current()),
            stop=lambda: self._stop_runner_service(current()))

    def _start_runner_service(self, runner: testing.Runner) -> None:
        if not self._start_runner(runner):
            raise RuntimeError(f"{runner.name} runs already, or the tests were shut down")
        self.set_status(f"running {runner.name}")

    def _stop_runner_service(self, runner: testing.Runner) -> None:
        self._stop_runner(runner)
        self.set_status(f"{runner.name} stopped")

    def _runner_detail(self, runner: testing.Runner) -> str:
        """What the last run of the runner came to, as its row in the Tests tab says it; the problem of a runner that cannot
        run (its tool is missing) while it has not run."""
        iterator = self._runner_iter(runner) if hasattr(self, "tests_store") else None
        target = self.tests_store[iterator][COL_OBJECT] if iterator is not None else None
        if isinstance(target, testing.RunResult):
            return _summary(target, False, False, None)[0]
        return runner.problem
