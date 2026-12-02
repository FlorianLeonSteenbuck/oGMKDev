"""The unit tests of the project in the bottom panel: the runners the folder has run as a service in the background. Each run
fills the tree as it finishes; the output of the selected runner is shown below, and a double click on a test opens its file.
"""

from __future__ import annotations

from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import testing  # noqa: E402
from .panels import _scrolled  # noqa: E402

COL_LABEL, COL_STATUS, COL_SECONDS, COL_WHERE, COL_LINE, COL_COLOUR, COL_COLOURED, COL_OBJECT = range(8)
STATUS_COLOURS = {testing.PASS: "#1a7f37", testing.FAIL: "#cf222e", testing.ERROR: "#bc4c00", testing.SKIP: "#6e7781"}
STATUS_WORDS = {testing.PASS: "pass", testing.FAIL: "fail", testing.ERROR: "error", testing.SKIP: "skip"}


class TestsMixin:
    """The Tests tab of the frame and the service that fills it."""

    def show_tests(self) -> None:
        if not hasattr(self, "tests_box"):
            self._build_tests()
        self.bottom.set_current_page(self.bottom.page_num(self.tests_box))

    def run_tests(self) -> None:
        """Runs every runner the project folder has; the tree fills as each one finishes."""
        runners = testing.find_runners(self.folder)
        self.show_tests()
        if not runners:
            self.set_status("no unit tests found in the project folder")
            return
        self.tests_store.clear()
        self.tests_output.get_buffer().set_text("")
        self._tests_service().request(runners)
        self.set_status(f"running {len(runners)} test runner(s)")

    def stop_tests(self) -> None:
        service = getattr(self, "_test_service", None)
        if service is None or not service.busy:
            self.set_status("no test run is running")
            return
        service.cancel()
        self.set_status("test run stopped")

    def shutdown_tests(self) -> None:
        service = getattr(self, "_test_service", None)
        if service is not None:
            service.shutdown()

    def _tests_service(self) -> testing.TestService:
        if getattr(self, "_test_service", None) is None:
            self._test_service = testing.TestService(
                lambda results, error: GLib.idle_add(self._tests_finished, results, error),
                self.task_progress,
                on_result=lambda result: GLib.idle_add(self._test_result_arrived, result))
        return self._test_service

    def _test_result_arrived(self, result: testing.RunResult) -> bool:
        runner = result.runner
        counts = testing.counts([result]) if result.cases else {}
        summary = result.problem or ", ".join(f"{counts[status]} {STATUS_WORDS[status]}"
                                               for status in (testing.PASS, testing.FAIL, testing.ERROR,
                                                              testing.SKIP) if counts.get(status))
        if not summary:
            summary = "no tests"
        failed = bool(result.problem) or any(case.status in (testing.FAIL, testing.ERROR) for case in result.cases)
        row = self.tests_store.append(None, [runner.name, summary, "", runner.folder, 0,
                                             STATUS_COLOURS[testing.FAIL] if failed else "", failed, result])
        for case in result.cases:
            where = (f"{case.file}:{case.line}" if case.line else case.file) if case.file else ""
            self.tests_store.append(row, [case.name, STATUS_WORDS[case.status], f"{case.seconds:.3f}", where,
                                          case.line, STATUS_COLOURS[case.status], True, case])
        self.tests_view.expand_all()
        return False

    def _tests_finished(self, results, error: Optional[str]) -> bool:
        if error:
            self.set_status(f"tests: {error}")
            return False
        totals = testing.counts(results)
        summary = ", ".join(f"{totals[status]} {STATUS_WORDS[status]}"
                            for status in (testing.PASS, testing.FAIL, testing.ERROR, testing.SKIP))
        self.set_status(f"tests finished: {summary}")
        return False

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
        run = Gtk.Button(label="Run tests")
        run.connect("clicked", lambda *_: self.run_tests())
        stop = Gtk.Button(label="Stop")
        stop.connect("clicked", lambda *_: self.stop_tests())
        bar.append(run)
        bar.append(stop)
        self.tests_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.tests_box.append(bar)
        self.tests_box.append(paned)
        self.bottom.append_page(self.tests_box, Gtk.Label(label="Tests"))
