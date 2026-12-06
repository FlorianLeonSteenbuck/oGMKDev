"""The Staging tab of the frame, and the machines behind it.

The tab (``staging_view.py``) shows what runs on the machines of the project's connections (the setting ``ogmkdev_staging_connections``,
global or of the project) and starts and stops it. Here the frame asks the machines in a thread of its own (``ogmkdev.staging``): a
machine that is slow, or an ssh tunnel that is being made, never holds the window. The tab is asked again when it is shown, when
Refresh is pressed, after every start or stop, and every ``ogmkdev_staging_refresh`` seconds while it is on top (0: only by hand). The
service is adopted into the Services tab, so it can be started (asking the machines) and stopped (giving up what is not done) there too.
"""

from __future__ import annotations

import os
import time
from typing import List, Optional, Tuple

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib  # noqa: E402

from .. import podman, theme  # noqa: E402
from ..settings import SETTINGS_BY_KEY, STAGING_KEY, SettingsStore, rows_of  # noqa: E402
from ..staging import Report, StagingService  # noqa: E402
from .staging_view import StagingView  # noqa: E402

TICK_MS = 1000            # how often the tab looks whether the machines are to be asked again
DEFAULT_REFRESH = 15      # seconds between two questions while the tab is on top (ogmkdev_staging_refresh)
DEFAULT_TIMEOUT = 8.0     # seconds a machine may take to answer (ogmkdev_staging_timeout)
SHUTDOWN_WAIT = 0.5       # seconds the closing frame waits for a question that is going


def _seconds(text: str, default: float) -> float:
    try:
        return max(0.0, float(text))
    except ValueError:
        return default


class StagingMixin:
    """Window methods; uses ``folder``, ``mode``, ``scheme``, ``manage``, ``set_status``, ``add_tool``, ``show_tool`` and
    ``tool_on_top``."""

    _staging_source = 0
    _staging_asked = 0.0          # when the machines were asked last (time.monotonic), 0: never
    _staging_interval = DEFAULT_REFRESH
    _staging_problems: List[str]

    # ---------------------------------------------------------------------------------------------------- the tab

    def _build_staging_view(self) -> None:
        """The Staging tab of the bottom panel, and the service behind it (adopted into the Services tab)."""
        self._staging_problems = []
        self.staging_service = StagingService(lambda report, error: GLib.idle_add(self._staging_arrived, report, error))
        error = theme.palette(self.mode, self.scheme)["breakpoint"]  # the red of the palette
        self.staging_view = StagingView(self._staging_act, self.refresh_staging, self.mode, error)
        self.add_tool("staging", self.staging_view)
        self.manage.services.adopt_job(
            "staging", lambda: self.staging_service, group="Staging",
            description="Asks the machines of the Staging tab (the Podman sockets of the settings) what runs on them, and starts and "
                        "stops what the tab is asked to, in a thread of its own",
            start=lambda *_args: self.refresh_staging(), stop=self.stop_staging)
        self._staging_source = GLib.timeout_add(TICK_MS, self._staging_tick)

    def show_staging_view(self) -> None:
        """Tools > Staging > Show Staging: the tab, with the machines asked now."""
        self.show_tool("staging")
        self.refresh_staging()

    def refresh_staging(self) -> None:
        """Tools > Staging > Refresh Machines: the machines of the settings are asked what they have."""
        connections, problems, timeout = self._staging_settings()
        self._staging_problems = problems
        self._staging_asked = time.monotonic()
        self.staging_service.request(connections, timeout)

    def stop_staging(self) -> None:
        """Gives up the question that is going and the actions that wait."""
        self.staging_service.cancel()
        self.set_status("staging stopped")

    def _staging_settings(self) -> Tuple[List[podman.Connection], List[str], float]:
        """The connections of the settings (and what is wrong with the rows that are none), and how long a machine may take. The
        seconds between two questions are kept for the timer."""
        store = SettingsStore(self.folder)
        probe = os.path.join(self.folder, "_")
        connections, problems = podman.parse_connections(rows_of(SETTINGS_BY_KEY[STAGING_KEY], store.value(STAGING_KEY, probe)))
        self._staging_interval = _seconds(store.value("ogmkdev_staging_refresh", probe), DEFAULT_REFRESH)
        return connections, problems, _seconds(store.value("ogmkdev_staging_timeout", probe), DEFAULT_TIMEOUT) or DEFAULT_TIMEOUT

    def _staging_tick(self) -> bool:
        """While the tab is on top: the machines are asked when it is first seen, and then every few seconds."""
        if self.staging_service.closed or not self.tool_on_top("staging") or self.staging_service.busy:
            return True
        if not self._staging_asked or (self._staging_interval and time.monotonic() - self._staging_asked >= self._staging_interval):
            self.refresh_staging()
        return True

    def _stop_staging(self) -> None:
        """The frame closes: the timer stops, and no question is asked afterwards. The ssh tunnels end."""
        if self._staging_source:
            GLib.source_remove(self._staging_source)
            self._staging_source = 0
        self.staging_service.shutdown(SHUTDOWN_WAIT)

    # ------------------------------------------------------------------------------------------------ the actions

    def _staging_act(self, machine: str, kind: str, name: str, action: str) -> None:
        """A start or a stop of the tab: it is queued, and the machines are asked afterwards (the tab shows them as they are then)."""
        self.staging_service.queue(machine, kind, name, action)
        self.refresh_staging()

    def staging_start_selected(self) -> None:
        """Tools > Staging > Start Selected: the pod or the container that is selected in the Staging tab."""
        self._staging_selected("start")

    def staging_stop_selected(self) -> None:
        """Tools > Staging > Stop Selected: the pod or the container that is selected in the Staging tab."""
        self._staging_selected("stop")

    def _staging_selected(self, action: str) -> None:
        picked = self.staging_view.selected()
        if picked is None:
            self.set_status("select a pod or a container in the Staging tab first")
            self.show_tool("staging")
        elif not (picked[1].can_start if action == "start" else picked[1].can_stop):
            done = "started" if action == "start" else "stopped"
            self.set_status(f"{picked[1].kind} {picked[1].name} on {picked[0].name} is {picked[1].state}: it cannot be {done}")
        else:
            self.staging_view.do(action, *picked)

    def _staging_arrived(self, report: Optional[Report], error: Optional[str]) -> bool:
        """The machines answered (the thread of the service hands it over here, to the thread of the window)."""
        if self.staging_service.closed:
            return False
        if error or report is None:
            self.set_status(f"staging: {error or 'no answer'}")
            return False
        self.staging_view.show(report.machines, self._staging_problems, report.outcomes)
        if report.outcomes:
            failed = [outcome.text for outcome in report.outcomes if not outcome.ok]
            self.set_status("; ".join(failed) if failed else report.outcomes[-1].text)
        return False
