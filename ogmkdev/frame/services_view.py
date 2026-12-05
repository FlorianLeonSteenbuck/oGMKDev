"""The Services tab of the frame: every service of the program in one table, and the controls the service manager gives.

A row is a service (``ogmkdev.manage.services.Status``): its name, the group and the kind it belongs to, what it is now
(running, idle, stopped or failed), a bar while it reports progress, a line of detail, and how often it was started. The
buttons start, stop and restart the selected service, and stop every service that runs. The view never asks the services
itself and nobody tells it when something changes: the frame hands it the statuses (``show``) when it asks the manager,
and the view keeps its rows, its selection and its scroll position between two calls.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Pango", "1.0")
from gi.repository import GLib, GObject, Gdk, Graphene, Gsk, Gtk, Pango  # noqa: E402

from ..manage.services import Status  # noqa: E402
from .panels import _scrolled  # noqa: E402

(COL_NAME, COL_GROUP, COL_KIND, COL_STATE, COL_COLOUR, COL_WEIGHT, COL_PERCENT, COL_PROGRESS, COL_PULSE, COL_BAR,
 COL_DETAIL, COL_RUNS, COL_TIP, COL_CAN_START, COL_CAN_STOP, COL_FILL, COL_TROUGH) = range(17)

STATE_COLOURS = {
    "light": {"running": "#1a7f37", "idle": "#6e7781", "stopped": "#9a6700", "failed": "#cf222e"},
    "dark": {"running": "#56d364", "idle": "#8b949e", "stopped": "#d29922", "failed": "#ff7b72"},
}
BOLD, NORMAL = 700, 400
BAR_WIDTH, BAR_HEIGHT, BAR_GAP = 96, 8, 8  # the bar, and the space between it and its steps ("3/10")
PULSE_STEPS = 10   # a bar of unknown size moves along the trough and back in twice this many calls of show
PULSE_SHARE = 0.3  # how much of the trough it covers
ACTIONS = (("start", "Start"), ("stop", "Stop"), ("restart", "Restart"), ("stop-all", "Stop all"))

Act = Callable[[str, Optional[str]], None]


def _detail_of(status: Status) -> str:
    """The line of detail: what the service says, and for a stream what went through its channel."""
    if status.detail or status.kind != "stream":
        return status.detail
    return (f"in: {status.sent} sent, {status.waiting_in} waiting; "
            f"out: {status.received} taken, {status.waiting_out} waiting")


def _tip_of(status: Status) -> str:
    """What the tooltip of a row says: the description, and what can be done with the service by hand."""
    by_hand = [word for word, can in (("start", status.can_start), ("stop", status.can_stop)) if can]
    controls = f"by hand: {', '.join(by_hand)}" if by_hand else "no controls: its owner starts and stops it"
    # a tooltip column is markup: the text must not be taken for tags
    return GLib.markup_escape_text("\n".join(part for part in (status.description, f"{status.kind} service, {controls}")
                                              if part))


class BarRenderer(Gtk.CellRenderer):
    """A bar in a cell, in the colours of the palette: the stock progress cell of GTK paints itself in the colour of its own
    theme and ignores the CSS of the program. ``percent`` is how far it is; a ``pulse`` of 0 or more is a bar of unknown
    size, which moves along the trough; ``label`` is written to the right of the bar."""

    __gtype_name__ = "OgmkdevBarRenderer"

    percent = GObject.Property(type=int, default=0)
    pulse = GObject.Property(type=int, default=-1)
    label = GObject.Property(type=str, default="")
    fill = GObject.Property(type=str, default="#7A2EC0")
    trough = GObject.Property(type=str, default="#DDDDDD")

    def do_get_preferred_width(self, widget):
        return BAR_WIDTH + BAR_GAP + 40, BAR_WIDTH + BAR_GAP + 40

    def do_get_preferred_height(self, widget):
        return BAR_HEIGHT, BAR_HEIGHT

    def do_snapshot(self, snapshot, widget, background_area, cell_area, flags):
        top = cell_area.y + (cell_area.height - BAR_HEIGHT) / 2
        self._pill(snapshot, cell_area.x, top, BAR_WIDTH, self._colour(self.trough))
        if self.pulse >= 0:
            phase = self.pulse % (2 * PULSE_STEPS)
            along = (phase if phase <= PULSE_STEPS else 2 * PULSE_STEPS - phase) / PULSE_STEPS
            block = BAR_WIDTH * PULSE_SHARE
            self._pill(snapshot, cell_area.x + along * (BAR_WIDTH - block), top, block, self._colour(self.fill))
        elif self.percent > 0:
            self._pill(snapshot, cell_area.x, top, max(BAR_HEIGHT, BAR_WIDTH * min(self.percent, 100) / 100),
                       self._colour(self.fill))
        if self.label:
            layout = widget.create_pango_layout(self.label)
            _width, height = layout.get_pixel_size()
            snapshot.save()
            snapshot.translate(Graphene.Point().init(cell_area.x + BAR_WIDTH + BAR_GAP,
                                                     cell_area.y + (cell_area.height - height) / 2))
            snapshot.append_layout(layout, widget.get_color())
            snapshot.restore()

    @staticmethod
    def _colour(text: str) -> Gdk.RGBA:
        colour = Gdk.RGBA()
        colour.parse(text)
        return colour

    @staticmethod
    def _pill(snapshot, x: float, y: float, width: float, colour: Gdk.RGBA) -> None:
        """A bar with round ends."""
        area = Graphene.Rect().init(x, y, width, BAR_HEIGHT)
        rounded = Gsk.RoundedRect()
        rounded.init_from_rect(area, BAR_HEIGHT / 2)
        snapshot.push_rounded_clip(rounded)
        snapshot.append_color(colour, area)
        snapshot.pop()


class ServicesView(Gtk.Box):
    """The table of the services and its buttons. ``act(action, name)`` is called for a click: the action is ``start``,
    ``stop``, ``restart`` (with the name of the selected service) or ``stop-all`` (without a name)."""

    def __init__(self, act: Act) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._act = act
        self.dark = False        # the frame says so: the states have lighter colours on a dark background
        self.accent = "#7A2EC0"  # the colours of the bar: its fill, and the trough under it
        self.trough = "#E4E1EA"
        self._beat = 0           # counts the calls of show: a job of unknown size pulses its bar
        self.store = Gtk.ListStore(str, str, str, str, str, int, int, str, int, bool, str, str, str, bool, bool, str, str)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_enable_search(False)
        self.view.set_tooltip_column(COL_TIP)
        self.view.get_selection().connect("changed", lambda _selection: self._sync_buttons())
        for heading, column, expand in (("Service", COL_NAME, False), ("Group", COL_GROUP, False),
                                        ("Kind", COL_KIND, False)):
            text = Gtk.CellRendererText()
            self.view.append_column(self._column(heading, text, expand, text=column))
        state = Gtk.CellRendererText()
        self.view.append_column(self._column("State", state, False, text=COL_STATE, foreground=COL_COLOUR,
                                             weight=COL_WEIGHT))
        bar = BarRenderer()
        self.view.append_column(self._column("Progress", bar, False, BAR_WIDTH + BAR_GAP + 48, percent=COL_PERCENT,
                                             label=COL_PROGRESS, pulse=COL_PULSE, visible=COL_BAR, fill=COL_FILL,
                                             trough=COL_TROUGH))
        detail = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        self.view.append_column(self._column("Detail", detail, True, text=COL_DETAIL))
        runs = Gtk.CellRendererText(xalign=1.0)
        self.view.append_column(self._column("Runs", runs, False, text=COL_RUNS))

        self.buttons: Dict[str, Gtk.Button] = {}
        bar_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar_box.set_margin_start(6)
        bar_box.set_margin_top(4)
        for action, label in ACTIONS:
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _button, action=action: self._clicked(action))
            self.buttons[action] = button
            bar_box.append(button)
        self.summary = Gtk.Label(xalign=1.0, hexpand=True)
        self.summary.add_css_class("dim-label")
        self.summary.set_margin_end(10)
        bar_box.append(self.summary)
        self.append(bar_box)
        self.append(_scrolled(self.view))
        self._sync_buttons()

    @staticmethod
    def _column(heading: str, renderer: Gtk.CellRenderer, expand: bool, width: int = 0,
                **attributes: int) -> Gtk.TreeViewColumn:
        """A column whose renderer takes its properties from the columns of the store (``text=COL_NAME``)."""
        column = Gtk.TreeViewColumn(heading, renderer, **attributes)
        column.set_resizable(True)
        column.set_expand(expand)
        if width:
            column.set_min_width(width)
        return column

    # ----------------------------------------------------------------------------------------------- the rows

    def show(self, statuses: Sequence[Status]) -> None:
        """Puts the services into the table: the rows of services that are gone leave, the rows that stay are changed where
        a value changed (so the selection and the scroll position stay), and a new service is a row at the end."""
        self._beat += 1
        names = {status.name for status in statuses}
        for row in [row for row in self.store if row[COL_NAME] not in names]:
            self.store.remove(row.iter)
        rows = {row[COL_NAME]: row for row in self.store}
        for status in statuses:
            values = self._values(status)
            row = rows.get(status.name)
            if row is None:
                self.store.append(values)
                continue
            for column, value in enumerate(values):
                if row[column] != value:
                    row[column] = value
        running = sum(1 for status in statuses if status.state == "running")
        failed = sum(1 for status in statuses if status.state == "failed")
        self.summary.set_text(f"{len(statuses)} service(s), {running} running" + (f", {failed} failed" if failed else ""))
        self._sync_buttons()

    def _values(self, status: Status) -> List[object]:
        colours = STATE_COLOURS["dark" if self.dark else "light"]
        percent, text, pulse, bar = 0, "", -1, False
        if status.progress:
            done, total = status.progress
            percent, text, bar = max(0, min(100, 100 * done // total if total else 0)), f"{done}/{total}", True
        elif status.state == "running" and status.kind == "job":
            pulse, bar = self._beat, True  # a job that does not know its size yet
        return [status.name, status.group, status.kind, status.state, colours.get(status.state, colours["idle"]),
                BOLD if status.state == "running" else NORMAL, percent, text, pulse, bar, _detail_of(status),
                str(status.runs), _tip_of(status), status.can_start, status.can_stop, self.accent, self.trough]

    def look(self, dark: bool, accent: str, trough: str) -> None:
        """The colours the frame has now: the states have lighter colours on a dark background, and the bar is in the accent
        of the palette. They take effect with the next ``show``."""
        self.dark, self.accent, self.trough = dark, accent, trough

    def names(self) -> List[str]:
        return [row[COL_NAME] for row in self.store]

    def row(self, name: str) -> Dict[str, str]:
        """What the table shows for a service, as text: its group, kind, state, progress, detail and runs."""
        for row in self.store:
            if row[COL_NAME] == name:
                return {"group": row[COL_GROUP], "kind": row[COL_KIND], "state": row[COL_STATE],
                        "progress": row[COL_PROGRESS] if row[COL_BAR] else "", "detail": row[COL_DETAIL],
                        "runs": row[COL_RUNS], "tip": row[COL_TIP]}
        raise KeyError(name)

    # ------------------------------------------------------------------------------------------- the controls

    def selected(self) -> Optional[str]:
        """The name of the selected service."""
        model, iterator = self.view.get_selection().get_selected()
        return model[iterator][COL_NAME] if iterator is not None else None

    def select(self, name: str) -> bool:
        for row in self.store:
            if row[COL_NAME] == name:
                self.view.get_selection().select_iter(row.iter)
                return True
        return False

    def _selected_row(self) -> Optional[Gtk.TreeModelRow]:
        model, iterator = self.view.get_selection().get_selected()
        return model[iterator] if iterator is not None else None

    def _sync_buttons(self) -> None:
        """A button is sensitive when its action can do something: a service is started when it can be and does not run,
        and stopped when it can be and runs; stop all needs a service that runs and can be stopped."""
        row = self._selected_row()
        running = row is not None and row[COL_STATE] == "running"
        self.buttons["start"].set_sensitive(row is not None and row[COL_CAN_START] and not running)
        self.buttons["stop"].set_sensitive(running and row[COL_CAN_STOP])
        self.buttons["restart"].set_sensitive(row is not None and row[COL_CAN_START] and row[COL_CAN_STOP])
        self.buttons["stop-all"].set_sensitive(any(other[COL_STATE] == "running" and other[COL_CAN_STOP]
                                                   for other in self.store))

    def _clicked(self, action: str) -> None:
        if action == "stop-all":
            self._act(action, None)
            return
        name = self.selected()
        if name is not None:
            self._act(action, name)
