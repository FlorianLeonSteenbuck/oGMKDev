"""The unit tests of the project in the bottom panel. Every runner the folder has is a row of its own, and each runner runs as
a service of its own in the background: Run all starts them side by side, Run selected starts the runner of the selected
row, and Stop selected or Stop all ends a run. Each finished run fills its row; the output of the selected runner is shown
below, and a double click on a test opens its file.
"""

from __future__ import annotations

from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import testing  # noqa: E402
from ..outcome import Failure  # noqa: E402
from .panels import _scrolled  # noqa: E402

COL_LABEL, COL_STATUS, COL_SECONDS, COL_WHERE, COL_LINE, COL_COLOUR, COL_COLOURED, COL_OBJECT = range(8)
STATUS_COLOURS = {testing.PASS: "#1a7f37", testing.FAIL: "#cf222e", testing.ERROR: "#bc4c00", testing.SKIP: "#6e7781"}
STATUS_WORDS = {testing.PASS: "pass", testing.FAIL: "fail", testing.ERROR: "error", testing.SKIP: "skip"}
STATUS_ORDER = (testing.PASS, testing.FAIL, testing.ERROR, testing.SKIP)


def _runner_of(target) -> testing.Runner:
    """The runner a row is about: the row holds the Runner, or the RunResult of its run."""
    return target.runner if isinstance(target, testing.RunResult) else target


def _summary(target, running: bool, stopped: bool, error: Optional[str]) -> tuple:
    """The result of a runner row as text, and whether the row shows a failure."""
    if error:
        return f"error: {error}", True
    if not isinstance(target, testing.RunResult):
        if running:
            return "running...", False
        return ("stopped" if stopped else "not run yet"), False
    if target.problem:
        return target.problem, True
    counts = testing.counts([target])
    text = ", ".join(f"{counts[status]} {STATUS_WORDS[status]}" for status in STATUS_ORDER if counts[status])
    failed = any(case.status in (testing.FAIL, testing.ERROR) for case in target.cases)
    return text or "no tests", failed


class TestsMixin:
    """The Tests tab of the frame and the services that run its runners."""

    def show_tests(self) -> None:
        if not hasattr(self, "tests_box"):
            self._build_tests()
        self.show_tool("tests")

    def run_tests(self) -> None:
        """Runs every runner of the project folder, each as a service of its own; they run side by side."""
        runners = testing.find_runners(self.folder)
        self.show_tests()
        if not runners:
            self.set_status("no unit tests found in the project folder")
            return
        self._list_runners(runners)
        started = sum(self._start_runner(runner) for runner in runners)
        self.set_status(f"running {started} test runner(s)" if started else "the test runners already run")

    def run_tests_configuration(self, config) -> bool:
        """Runs the unit tests of a run configuration: its runners get their rows in the Tests tab, beside those of the
        folder, and each runs as a service of its own. False, with the reason on the status line, when none can start."""
        runners = testing.configured_runners(config, self.folder)
        if isinstance(runners, Failure):
            self.set_status(str(runners))
            return False
        self.show_tests()
        self._list_runners(runners, replace=False)
        if not sum(self._start_runner(runner) for runner in runners):
            self.set_status(f"{config.name} already runs")
            return False
        self.set_status(f"running {config.name}")
        return True

    def _configured_runs(self) -> list:
        """The runners of configurations that run now."""
        if not hasattr(self, "tests_store"):
            return []
        services = self._tests_services()
        return [runner for runner in self._listed_runners() if runner.configured and services.busy(runner)]

    def run_selected_test_runner(self) -> None:
        """Runs the runner of the selected row (a selected test belongs to its runner) as a service of its own."""
        runner = self._selected_runner()
        if runner is None:
            self.set_status("select a test runner in the Tests tab first")
            return
        if not self._start_runner(runner):
            self.set_status(f"{runner.name} already runs")
            return
        self.set_status(f"running {runner.name}")

    def stop_tests(self) -> None:
        """Stops every runner that runs; their rows say they are stopped."""
        services = self._tests_services()
        running = [runner for runner in self._listed_runners() if services.busy(runner)]
        if not running:
            self.set_status("no test run is running")
            return
        for runner in running:
            self._stop_runner(runner)
        self.set_status("test run stopped")

    def stop_selected_test_runner(self) -> None:
        runner = self._selected_runner()
        if runner is None:
            self.set_status("select a test runner in the Tests tab first")
            return
        if not self._tests_services().busy(runner):
            self.set_status(f"{runner.name} does not run")
            return
        self._stop_runner(runner)
        self.set_status(f"{runner.name} stopped")

    def shutdown_tests(self) -> None:
        services = getattr(self, "_runner_services", None)
        if services is not None:
            services.shutdown()

    # ------------------------------------------------------------ services and rows

    def _tests_services(self) -> testing.RunnerServices:
        if getattr(self, "_runner_services", None) is None:
            self._runner_services = testing.RunnerServices(
                lambda runner, result, error: GLib.idle_add(self._runner_finished, runner, result, error))
        return self._runner_services

    def _start_runner(self, runner: testing.Runner) -> bool:
        if not self._tests_services().spawn(runner):
            return False
        self._put_runner(runner, running=True)
        return True

    def _stop_runner(self, runner: testing.Runner) -> None:
        self._tests_services().cancel(runner)
        self._put_runner(runner, stopped=True)

    def _runner_finished(self, runner: testing.Runner, result: Optional[testing.RunResult], error: Optional[str]) -> bool:
        """A run has finished, or failed: its row shows the outcome, and the status line the state of all the runs."""
        self._put_runner(result if result is not None else runner, error=error)
        services = self._tests_services()
        if services.running():
            self.set_status(f"running {services.running()} test runner(s)")
        elif error:
            self.set_status(f"tests: {error}")
        else:
            totals = testing.counts(target for target in self._targets() if isinstance(target, testing.RunResult))
            self.set_status("tests finished: " + ", ".join(f"{totals[status]} {STATUS_WORDS[status]}"
                                                           for status in STATUS_ORDER))
        return False

    def _targets(self) -> list:
        """What each row holds: the Runner, or the RunResult of its run."""
        return [row[COL_OBJECT] for row in self.tests_store]

    def _listed_runners(self) -> list:
        return [_runner_of(target) for target in self._targets()]

    def _runner_iter(self, runner: testing.Runner):
        """The iterator of the runner's row, or None when the runner has no row."""
        key = testing.RunnerServices.key(runner)
        iterator = self.tests_store.get_iter_first()
        while iterator is not None:
            if testing.RunnerServices.key(_runner_of(self.tests_store[iterator][COL_OBJECT])) == key:
                return iterator
            iterator = self.tests_store.iter_next(iterator)
        return None

    def _list_runners(self, runners, replace: bool = True) -> None:
        """One row for each runner: the rows of runners of the folder that are gone go, and the rows that are left keep their
        results until the runner runs again. The rows of the runners of configurations stay (a configuration is run on its
        own); ``replace`` false takes nothing away."""
        self._adopt_runners(runners, replace)  # each runner is a service of the Services tab
        wanted = {testing.RunnerServices.key(runner) for runner in runners}
        for runner in self._listed_runners() if replace else ():
            if testing.RunnerServices.key(runner) not in wanted and not runner.configured:
                self.tests_store.remove(self._runner_iter(runner))
        for runner in runners:
            if self._runner_iter(runner) is None:
                self._put_runner(runner, running=self._tests_services().busy(runner))

    def _put_runner(self, target, running: bool = False, stopped: bool = False, error: Optional[str] = None) -> None:
        """Puts a runner in its row, which keeps its place: ``target`` is the Runner, or the RunResult of its run whose
        cases become the children of the row."""
        runner = _runner_of(target)
        iterator = self._runner_iter(runner)
        selected = False
        if iterator is None:
            position = len(self.tests_store)
        else:
            position = self.tests_store.get_path(iterator).get_indices()[0]
            selected = self.tests_view.get_selection().iter_is_selected(iterator)
            self.tests_store.remove(iterator)
        summary, failed = _summary(target, running, stopped, error)
        # the colour column always holds a colour GTK can parse (an empty one is a warning); the flag says whether it is used
        row = self.tests_store.insert(None, position, [runner.name, summary, "", runner.folder, 0,
                                                       STATUS_COLOURS[testing.FAIL], failed, target])
        for case in target.cases if isinstance(target, testing.RunResult) else ():
            where = (f"{case.file}:{case.line}" if case.line else case.file) if case.file else ""
            self.tests_store.append(row, [case.name, STATUS_WORDS[case.status], f"{case.seconds:.3f}", where,
                                          case.line, STATUS_COLOURS[case.status], True, case])
        if selected:
            self.tests_view.get_selection().select_iter(row)  # the output below follows the row that changed
        self.tests_view.expand_all()

    def _selected_runner(self) -> Optional[testing.Runner]:
        """The runner of the selected row: a selected test shows the runner it belongs to."""
        model, iterator = self.tests_view.get_selection().get_selected()
        if iterator is None:
            return None
        row = model[iterator]
        if row.parent is not None:
            row = row.parent
        return _runner_of(row[COL_OBJECT])

    # ------------------------------------------------------------ the tab

    def _on_tests_selected(self, selection: Gtk.TreeSelection) -> None:
        model, iterator = selection.get_selected()
        if iterator is None:
            return
        target = model[iterator][COL_OBJECT]
        if isinstance(target, testing.RunResult):
            text = target.output or "(no output)"
            if target.problem:
                text = f"{target.problem}\n\n{text}"
        elif isinstance(target, testing.Case):
            text = target.message or f"{target.name}: {STATUS_WORDS[target.status]}"
        else:
            text = ""
        self.tests_output.get_buffer().set_text(text)

    def _on_tests_activated(self, _view, path, _column) -> None:
        target = self.tests_store[self.tests_store.get_iter(path)][COL_OBJECT]
        if isinstance(target, testing.Case) and target.file:
            self.open_file(target.file, max(target.line, 1), 1)

    def _build_tests(self) -> None:
        self.tests_store = Gtk.TreeStore(str, str, str, str, int, str, bool, object)
        self.tests_view = Gtk.TreeView(model=self.tests_store)
        self.tests_view.set_enable_search(False)
        self.tests_view.append_column(Gtk.TreeViewColumn("Runner / test", Gtk.CellRendererText(), text=COL_LABEL))
        for heading, column_index in (("Result", COL_STATUS), ("Time", COL_SECONDS), ("Where", COL_WHERE)):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(heading, renderer, text=column_index)
            column.add_attribute(renderer, "foreground", COL_COLOUR)
            column.add_attribute(renderer, "foreground-set", COL_COLOURED)
            self.tests_view.append_column(column)
        self.tests_view.connect("row-activated", self._on_tests_activated)
        self.tests_view.get_selection().connect("changed", self._on_tests_selected)
        self.tests_output = Gtk.TextView(editable=False, monospace=True)
        self.tests_output.set_cursor_visible(False)
        paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        paned.set_start_child(_scrolled(self.tests_view))
        paned.set_end_child(_scrolled(self.tests_output))
        paned.set_position(220)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_margin_start(6)
        bar.set_margin_top(4)
        for label, action in (("Run all", self.run_tests), ("Run selected", self.run_selected_test_runner),
                              ("Stop selected", self.stop_selected_test_runner), ("Stop all", self.stop_tests)):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _button, action=action: action())
            bar.append(button)
        self.tests_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.tests_box.append(bar)
        self.tests_box.append(paned)
        self.add_tool("tests", self.tests_box)
