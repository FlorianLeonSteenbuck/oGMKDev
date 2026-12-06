"""The Run Configurations dialog: the run and debug configurations of the project, made and edited. The type of a new
configuration says what debugs it: a shell script, a Python script and unit tests are run only, a native program is debugged
with GDB and a PHP script with XDebug (the kinds of ogmkdev.runconfig). Each kind has the fields of its own, and every kind has a working
folder and environment variables. The configurations are saved in the project's .run folder. A configuration keeps its name
and its type when it is edited, because the name is its file name; one of a type that is not listed here is shown, and edited
in its own file.

Failures are return values (see ogmkdev.outcome); the dialog shows them and keeps what the form holds.
"""

from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .. import runconfig, testing  # noqa: E402
from ..debug import launch  # noqa: E402
from ..outcome import Failure  # noqa: E402

DIM_CSS = "dim-label"


class Choice(Gtk.DropDown):
    """A line of the form that is a choice: a drop-down that is used as an entry is, its text is the chosen one. A text that is
    not among the choices (a configuration written by hand) is shown as one more, for as long as it is the one shown."""

    def __init__(self, choices) -> None:
        super().__init__(model=Gtk.StringList.new(list(choices)), hexpand=True)
        self._choices = list(choices)

    def get_text(self) -> str:
        item = self.get_selected_item()
        return item.get_string() if item is not None else ""

    def set_text(self, text: str) -> None:
        model = self.get_model()
        while model.get_n_items() > len(self._choices):  # the text of the configuration shown before
            model.remove(model.get_n_items() - 1)
        if text and text not in self._choices:
            model.append(text)
        self.set_selected(self._choices.index(text) if text in self._choices else (model.get_n_items() - 1 if text else 0))

    def set_editable(self, editable: bool) -> None:
        self.set_sensitive(editable)

    def set_placeholder_text(self, _text: str) -> None:  # a choice is always one of the choices
        pass


class RunConfigurationDialog(Gtk.Window):
    def __init__(self, parent: Gtk.Window, project_dir: str, on_saved: Callable[[str], None]) -> None:
        super().__init__(title="Run Configurations", transient_for=parent, modal=True)
        self.set_default_size(820, 560)
        self.project_dir = project_dir
        self.on_saved = on_saved
        self._configs: List[runconfig.RunConfiguration] = []
        self._current: Optional[runconfig.RunConfiguration] = None  # the configuration in the form; None for a new one
        self._new_kind = 0  # the kind a new configuration starts as: the one chosen for the last new configuration
        self._labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)  # the labels of every grid are one column

        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.connect("row-selected", lambda _list, row: self._row_selected(row))
        new = Gtk.Button(label="New Configuration")
        new.connect("clicked", lambda _button: self.new_configuration())
        list_scroller = Gtk.ScrolledWindow()
        list_scroller.set_vexpand(True)
        list_scroller.set_child(self.list)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.append(new)
        left.append(list_scroller)

        self.name = Gtk.Entry(hexpand=True)
        self.kind_choice = Gtk.DropDown.new_from_strings([kind.label for kind in runconfig.KINDS])
        self.kind_choice.set_hexpand(True)
        self.kind_choice.connect("notify::selected", lambda *_: self._kind_chosen())
        self.about = Gtk.Label(xalign=0, wrap=True)
        self.about.add_css_class(DIM_CSS)
        self.fields: Dict[str, Dict[str, Gtk.Widget]] = {}  # the entries of each kind: kind key, then option
        self.pages = Gtk.Stack(vhomogeneous=False)  # the fields of the chosen kind
        for kind in runconfig.KINDS:
            self.pages.add_named(self._page(kind), kind.key)
        self.folder = Gtk.Entry(hexpand=True)
        self.environment = Gtk.TextView()
        self.environment.set_monospace(True)
        environment_scroller = Gtk.ScrolledWindow()
        environment_scroller.set_min_content_height(90)
        environment_scroller.set_child(self.environment)

        head = Gtk.Grid(column_spacing=8, row_spacing=6)
        for row, (label, widget) in enumerate((("Name", self.name), ("Type", self.kind_choice))):
            head.attach(self._label(label), 0, row, 1, 1)
            head.attach(widget, 1, row, 1, 1)
        tail = Gtk.Grid(column_spacing=8, row_spacing=6)
        for row, (label, widget) in enumerate((("Working folder", self.folder), ("Environment", environment_scroller))):
            tail.attach(self._label(label), 0, row, 1, 1)
            tail.attach(widget, 1, row, 1, 1)
        environment_hint = Gtk.Label(label="Environment: KEY=VALUE, one variable per line", xalign=0)
        environment_hint.add_css_class(DIM_CSS)

        self.message = Gtk.Label(xalign=0, wrap=True)
        self.message.add_css_class(DIM_CSS)
        self._save_button = Gtk.Button(label="Save")
        self._save_button.add_css_class("suggested-action")
        self._save_button.connect("clicked", lambda _button: self.save())
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda _button: self.destroy())
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        buttons.set_halign(Gtk.Align.END)
        buttons.append(close)
        buttons.append(self._save_button)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.set_hexpand(True)
        for part in (head, self.about, self.pages, tail, environment_hint, self.message, buttons):
            right.append(part)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_start_child(left)
        paned.set_end_child(right)
        paned.set_position(260)
        paned.set_vexpand(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.append(paned)
        self.set_child(box)
        self.reload()

    def _label(self, text: str) -> Gtk.Label:
        label = Gtk.Label(label=text, xalign=0)
        self._labels.add_widget(label)
        return label

    def _page(self, kind: runconfig.Kind) -> Gtk.Grid:
        """The lines of one kind: a label and an entry for each of its fields."""
        grid = Gtk.Grid(column_spacing=8, row_spacing=6)
        entries: Dict[str, Gtk.Widget] = {}
        for row, line in enumerate(kind.fields):
            entry = Choice(line.choices) if line.choices else Gtk.Entry(hexpand=True)
            if line.placeholder:
                entry.set_placeholder_text(line.placeholder)
            if line.hint:
                entry.set_tooltip_text(line.hint)
            grid.attach(self._label(line.label), 0, row, 1, 1)
            grid.attach(entry, 1, row, 1, 1)
            entries[line.option] = entry
        self.fields[kind.key] = entries
        return grid

    # ------------------------------------------------------------ the kind

    def kind(self) -> Optional[runconfig.Kind]:
        """The kind the form shows: the chosen one, none while a configuration of another type is shown."""
        chosen = self.kind_choice.get_selected()
        return runconfig.KINDS[chosen] if chosen < len(runconfig.KINDS) else None

    def choose(self, key: str) -> None:
        """Chooses the kind of the new configuration (a configuration that exists keeps its kind)."""
        self.kind_choice.set_selected(next(number for number, kind in enumerate(runconfig.KINDS) if kind.key == key))
        self._kind_chosen()

    def field(self, option: str) -> Gtk.Widget:
        """The entry of an option in the form of the chosen kind: an entry, or a Choice for a line that is a choice."""
        return self.fields[self.kind().key][option]

    def _kind_chosen(self) -> None:
        kind = self.kind()
        if kind is None:
            return
        self.pages.set_visible_child_name(kind.key)
        self.about.set_text(kind.about)
        if self._current is None:
            self._new_kind = runconfig.KINDS.index(kind)

    # ------------------------------------------------------------ the list

    def reload(self, select: str = "") -> None:
        """Reads the configurations of the project and lists them. The one named ``select`` is shown; without it, or when
        no configuration has that name, the form is empty for a new configuration."""
        self._configs = runconfig.discover(self.project_dir)
        while (row := self.list.get_row_at_index(0)) is not None:
            self.list.remove(row)
        for config in self._configs:
            label = Gtk.Label(label=config.name, xalign=0)
            label.set_margin_start(8)
            label.set_margin_end(8)
            label.set_margin_top(4)
            label.set_margin_bottom(4)
            row = Gtk.ListBoxRow()
            row.set_child(label)
            self.list.append(row)
        chosen = next((number for number, config in enumerate(self._configs) if config.name == select), None)
        if chosen is None:
            self.new_configuration()
        else:
            self.list.select_row(self.list.get_row_at_index(chosen))

    def _row_selected(self, row: Optional[Gtk.ListBoxRow]) -> None:
        if row is not None:  # a cleared selection keeps the form as it is
            self._show(self._configs[row.get_index()])

    # ------------------------------------------------------------ the form

    def _show(self, config: runconfig.RunConfiguration) -> None:
        """Puts a configuration into the form. It is edited when its kind is one of those of the dialog and it runs what
        its fields say; a shell configuration that runs a script file is edited in its file, like one of another type."""
        self._current = config
        kind = runconfig.kind_of(config)
        self.name.set_text(config.name)
        self.name.set_editable(False)
        self.folder.set_text(config.option("WORKING_DIRECTORY", "") or runconfig.DEFAULT_WORKING_DIRECTORY)
        self.environment.get_buffer().set_text(runconfig.environment_text(config.envs))
        self.kind_choice.set_sensitive(False)  # the type is what the fields are: it does not change
        if kind is None:
            self.kind_choice.set_selected(Gtk.INVALID_LIST_POSITION)
            self.pages.set_visible(False)
            self.about.set_text("")
            self._set_editable(False)
            self.message.set_text(f"{config.name} is of the type {config.type}: it is edited in its file in the .run folder.")
            return
        self.pages.set_visible(True)
        self.kind_choice.set_selected(runconfig.KINDS.index(kind))
        self._kind_chosen()
        for option, entry in self.fields[kind.key].items():
            entry.set_text(config.option(option, "") or "")
        if kind.type == runconfig.SHELL_TYPE and config.option("SCRIPT_PATH"):
            self._set_editable(False)
            self.message.set_text(f"{config.name} runs a script file: it is edited in its file in the .run folder.")
            return
        self._set_editable(True)
        self.message.set_text("")

    def new_configuration(self, kind: Optional[str] = None) -> None:
        """An empty form for a new configuration, of the kind with this key, else of the kind chosen for the last one."""
        self._current = None
        self.list.unselect_all()
        self.name.set_text("")
        self.name.set_editable(True)
        for entries in self.fields.values():
            for entry in entries.values():
                entry.set_text("")
        self.folder.set_text(runconfig.DEFAULT_WORKING_DIRECTORY)
        self.environment.get_buffer().set_text("")
        self._set_editable(True)
        self.pages.set_visible(True)
        self.kind_choice.set_sensitive(True)
        if kind is None:
            self.kind_choice.set_selected(self._new_kind)
            self._kind_chosen()
        else:
            self.choose(kind)
        self.message.set_text("A new configuration is saved as .run/<name>.run.xml in the project folder.")

    def _set_editable(self, editable: bool) -> None:
        for entries in self.fields.values():
            for entry in entries.values():
                entry.set_editable(editable)
        self.folder.set_editable(editable)
        self.environment.set_editable(editable)
        self._save_button.set_sensitive(editable)

    def _environment_text(self) -> str:
        buffer = self.environment.get_buffer()
        start, end = buffer.get_bounds()
        return buffer.get_text(start, end, False)

    # ------------------------------------------------------------ saving

    def save(self) -> None:
        """Writes the form to .run/<name>.run.xml. A new name must not name a file that exists: it is not overwritten."""
        if not self._save_button.get_sensitive():  # what is shown is edited in its file
            return
        name = self._current.name if self._current is not None else runconfig.valid_name(self.name.get_text())
        if isinstance(name, Failure):
            self.message.set_text(str(name))
            return
        kind = runconfig.kind_of(self._current) if self._current is not None else self.kind()
        path = runconfig.configuration_path(self.project_dir, name)
        if self._current is None and os.path.exists(path):
            self.message.set_text(f"{name} exists: choose another name, or select it in the list to edit it")
            return
        envs = runconfig.environment_from_text(self._environment_text())
        if isinstance(envs, Failure):
            self.message.set_text(str(envs))
            return
        values = {option: entry.get_text() for option, entry in self.fields[kind.key].items()}
        config = runconfig.configuration(kind, name, values, self.folder.get_text(), envs, base=self._current)
        if isinstance(config, Failure):
            self.message.set_text(str(config))
            return
        try:
            runconfig.save(config, path)
        except OSError as problem:
            self.message.set_text(f"not saved: {problem}")
            return
        self.on_saved(name)
        self.reload(select=name)
        self.message.set_text(f"Saved {path}.{self._note(kind, config)}")

    def _note(self, kind: runconfig.Kind, config: runconfig.RunConfiguration) -> str:
        """What is wrong with a saved configuration that does not keep it from being saved: it cannot run on this computer."""
        arguments = (config.option("PARAMETERS") or "").strip()
        if kind.type == runconfig.SHELL_TYPE and arguments and not runconfig.reads_arguments(config.option("SCRIPT_TEXT", "")):
            return " The command does not read the arguments ($@, $1, ...), so they are not passed on."
        if kind.type == runconfig.TESTS_TYPE:
            runners = testing.configured_runners(config, self.project_dir)
            return f" It does not run now: {runners}." if isinstance(runners, Failure) else ""
        missing = launch.missing_debugger(config, self.project_dir)
        return f" It cannot be debugged on this computer: {missing}." if missing else ""
