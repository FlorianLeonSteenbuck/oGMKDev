"""The controls of the settings dialog that GTK has no widget for: a list as rows, buttons side by side, the preview of a style.

They know nothing of settings: each one is given what it shows and a function it calls when the person changes it, and the
dialog (``settings_dialog.py``) joins them to the settings by their UI reference.

* ``ListEditor``: a list as rows below each other, each with a button that removes it, and "Add row" below. A row is what its
  ``RowKind`` makes: a line of text (``TextRow``), a name with a role (``RuleRow``), a keyword with a priority (``PairRow``), a
  machine of the Staging tool with its name and the address of its Podman socket (``ConnectionRow``), a
  code template with its trigger and its body of several lines (``TemplateRow``). A list whose order matters (the folder rules:
  the first row that fits wins) has buttons that move a row up and down. Enter in a row opens the next one; a row that is blank
  is not a value, and stays as it is until the page is built again.
* ``SwitchList``: a switch for each of some things (the built-in code templates of a language), with their names and what they
  are; it tells which are off.
* ``Segmented``: a few short choices as buttons side by side, one of them down. It answers like a ``Gtk.DropDown``
  (``get_selected``, ``set_selected``), so what drives a drop-down drives it too.
* ``StylePreview``: a TODO keyword as the editor shows it, with the colours and the flags the settings say; it follows them.

Everything here is plain GTK 4, so it takes the look of the frame (``ogmkdev/frame/theme.py``) as the rest does.
"""

from __future__ import annotations

from typing import Callable, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ..templates import escape, unescape  # noqa: E402

Changed = Callable[[], None]


class RowParts(NamedTuple):
    """What a ``RowKind`` makes of one row: its widgets, the function that reads the text of the row back, and the entry that takes
    the focus and answers Enter (None when the row has none)."""

    widgets: List[Gtk.Widget]
    text: Callable[[], str]
    entry: Optional[Gtk.Entry]


class RowKind:
    """How the rows of a list look and what text they hold: ``build`` makes a row from its text and calls ``changed`` whenever the
    person changes it. A row whose ``text()`` is blank is no value."""

    def build(self, text: str, changed: Changed) -> RowParts:  # pragma: no cover - the kinds below
        raise NotImplementedError


class TextRow(RowKind):
    """A line of text: a folder name, a pattern."""

    def __init__(self, placeholder: str = "") -> None:
        self.placeholder = placeholder

    def build(self, text: str, changed: Changed) -> RowParts:
        entry = Gtk.Entry(text=text, placeholder_text=self.placeholder)
        entry.set_width_chars(22)
        entry.connect("changed", lambda _entry: changed())
        return RowParts([entry], lambda: entry.get_text().strip(), entry)


class RuleRow(RowKind):
    """A name and a role: ``web=assets``. The name is a line of text, the role one of ``roles`` (worded by ``label``). A role the
    list does not know (a hand-written file) is kept in the drop-down, so it survives the dialog."""

    def __init__(self, roles: Sequence[str], label: Callable[[str], str] = str, placeholder: str = "") -> None:
        self.roles, self.label, self.placeholder = tuple(roles), label, placeholder
        # the drop-downs of all rows are as wide as the widest, so the buttons after them stand below each other
        self.widths = Gtk.SizeGroup.new(Gtk.SizeGroupMode.HORIZONTAL)

    def build(self, text: str, changed: Changed) -> RowParts:
        name, separator, role = text.rpartition("=")
        if not separator:
            name, role = text, self.roles[0]
        roles = list(self.roles) if role in self.roles or not role.strip() else list(self.roles) + [role]
        entry = Gtk.Entry(text=name.strip(), placeholder_text=self.placeholder)
        entry.set_width_chars(22)
        dropdown = Gtk.DropDown.new_from_strings([self.label(item) for item in roles])
        dropdown.set_selected(roles.index(role.strip()) if role.strip() in roles else 0)
        self.widths.add_widget(dropdown)
        entry.connect("changed", lambda _entry: changed())
        dropdown.connect("notify::selected", lambda _dropdown, _spec: changed())

        def read() -> str:
            chosen = dropdown.get_selected()
            word = roles[chosen] if chosen < len(roles) else roles[0]
            return f"{entry.get_text().strip()}={word}" if entry.get_text().strip() else ""

        return RowParts([entry, dropdown], read, entry)


class PairRow(RowKind):
    """A keyword and a priority: ``TODO:3``."""

    def __init__(self, placeholder: str = "", maximum: int = 99) -> None:
        self.placeholder, self.maximum = placeholder, maximum

    def build(self, text: str, changed: Changed) -> RowParts:
        keyword, _separator, priority = text.partition(":")
        entry = Gtk.Entry(text=keyword.strip(), placeholder_text=self.placeholder)
        entry.set_width_chars(16)
        spin = Gtk.SpinButton.new_with_range(0, self.maximum, 1)
        spin.set_value(float(priority.strip()) if priority.strip().isdigit() else 1.0)
        entry.connect("changed", lambda _entry: changed())
        spin.connect("value-changed", lambda _spin: changed())

        def read() -> str:
            word = entry.get_text().strip()
            return f"{word}:{int(spin.get_value())}" if word else ""

        return RowParts([entry, spin], read, entry)


class ConnectionRow(RowKind):
    """A machine of the Staging tool: its name and the address of its Podman socket, ``eu=ssh://deploy@eu.example.com/run/podman.sock``
    (``ogmkdev/podman.py`` reads it). The row says what is typed and keeps nothing secret: an address with a password is no value, the
    settings refuse it."""

    def __init__(self, name_hint: str = "name", address_hint: str = "unix, ssh://user@host/path/to/podman.sock or tcp://host:8888") -> None:
        self.name_hint, self.address_hint = name_hint, address_hint

    def build(self, text: str, changed: Changed) -> RowParts:
        name, _separator, address = text.partition("=")
        entry = Gtk.Entry(text=name.strip(), placeholder_text=self.name_hint)
        entry.set_width_chars(10)
        where = Gtk.Entry(text=address.strip(), placeholder_text=self.address_hint, hexpand=True)
        where.set_width_chars(46)
        entry.connect("changed", lambda _entry: changed())
        where.connect("changed", lambda _entry: changed())

        def read() -> str:
            word, place = entry.get_text().strip(), where.get_text().strip()
            return f"{word}={place}" if word or place else ""

        return RowParts([entry, where], read, entry)


class TemplateRow(RowKind):
    """A code template: its trigger on one line, and its body in a box of several lines. The text of the row is the trigger, a tab
    and the body as the EditorConfig file keeps it (a line break is written \\n): ``fn\\tfn(${args:x}) => $0;``."""

    def __init__(self, placeholder: str = "trigger") -> None:
        self.placeholder = placeholder

    def build(self, text: str, changed: Changed) -> RowParts:
        trigger, _tab, body = text.partition("\t")
        entry = Gtk.Entry(text=trigger.strip(), placeholder_text=self.placeholder)
        entry.set_width_chars(12)
        entry.set_max_width_chars(24)
        entry.set_valign(Gtk.Align.START)
        view = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=4, bottom_margin=4, left_margin=6,
                            right_margin=6)
        view.get_buffer().set_text(unescape(body))
        scroll = Gtk.ScrolledWindow(has_frame=True, min_content_height=72, min_content_width=420, hexpand=True)
        scroll.set_child(view)
        entry.connect("changed", lambda _entry: changed())
        view.get_buffer().connect("changed", lambda _buffer: changed())

        def read() -> str:
            word = entry.get_text().strip()
            buffer = view.get_buffer()
            return f"{word}\t{escape(buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False))}" if word else ""

        return RowParts([entry, scroll], read, entry)


def icon_button(icon: str, tooltip: str) -> Gtk.Button:
    """A small flat button with an icon of the frame's icon theme."""
    button = Gtk.Button.new_from_icon_name(icon)
    button.add_css_class("flat")
    button.set_tooltip_text(tooltip)
    return button


class _Row:
    """One row of a ``ListEditor``: the box that holds its widgets and the buttons, and what its kind made of it."""

    def __init__(self, box: Gtk.Box, parts: RowParts) -> None:
        self.box, self.parts = box, parts

    def text(self) -> str:
        return self.parts.text().strip()


class ListEditor(Gtk.Box):
    """A list as rows. ``on_change`` is called with the rows (their texts, blank ones left out) whenever the person adds,
    edits, moves or removes one; ``set_rows`` puts rows in without calling it."""

    def __init__(self, rows: Sequence[str], on_change: Callable[[List[str]], None], kind: Optional[RowKind] = None,
                 add_label: str = "Add row", ordered: bool = False, remove_tip: str = "Remove this row") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.kind = kind or TextRow()
        self.on_change = on_change
        self.ordered = ordered
        self.remove_tip = remove_tip
        self.add_css_class("ogmkdev-rows")
        self.set_halign(Gtk.Align.START)
        self._rows: List[_Row] = []
        self._building = False  # rows are being put in: that is no change by the person
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_button = Gtk.Button()
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        content.append(Gtk.Image.new_from_icon_name("list-add-symbolic"))
        content.append(Gtk.Label(label=add_label))
        self.add_button.set_child(content)
        self.add_button.add_css_class("flat")
        self.add_button.set_halign(Gtk.Align.START)
        self.add_button.set_tooltip_text(add_label)
        self.add_button.connect("clicked", lambda _button: self.add())
        self.append(self.rows_box)
        self.append(self.add_button)
        self.set_rows(rows)

    # ------------------------------------------------------------ the rows

    def rows(self) -> List[str]:
        """The texts of the rows in their order, blank ones left out."""
        return [text for text in (row.text() for row in self._rows) if text]

    def row_count(self) -> int:
        """How many rows are on show, blank ones too."""
        return len(self._rows)

    def set_rows(self, rows: Sequence[str]) -> None:
        """Shows these rows instead of the ones on show; calls nothing. When they are the rows shown already, nothing is rebuilt
        (a row that is being typed in keeps its place and its focus)."""
        if list(rows) == self.rows():
            return
        self._building = True
        try:
            for row in self._rows:
                self.rows_box.remove(row.box)
            self._rows = []
            for text in rows:
                self._append(text)
        finally:
            self._building = False

    def add(self, text: str = "", focus: bool = True) -> _Row:
        """Appends a row (an empty one by default) and puts the cursor in it. A row with text is a change."""
        row = self._append(text)
        if focus and row.parts.entry is not None:
            row.parts.entry.grab_focus()
        if text.strip():
            self._notify()
        return row

    def _append(self, text: str) -> _Row:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        holder: List[_Row] = []
        parts = self.kind.build(text, lambda: self._notify())
        for widget in parts.widgets:
            box.append(widget)
        if self.ordered:
            up = icon_button("go-up-symbolic", "Move this row up")
            down = icon_button("go-down-symbolic", "Move this row down")
            up.connect("clicked", lambda _button: self.move(holder[0], -1))
            down.connect("clicked", lambda _button: self.move(holder[0], 1))
            box.append(up)
            box.append(down)
        remove = icon_button("list-remove-symbolic", self.remove_tip)
        remove.connect("clicked", lambda _button: self.remove(holder[0]))
        box.append(remove)
        row = _Row(box, parts)
        holder.append(row)
        if parts.entry is not None:
            parts.entry.connect("activate", lambda _entry: self._enter(row))
        self._rows.append(row)
        self.rows_box.append(box)
        return row

    def remove(self, row: _Row) -> None:
        if row not in self._rows:
            return
        self._rows.remove(row)
        self.rows_box.remove(row.box)
        self._notify()

    def move(self, row: _Row, step: int) -> None:
        """Moves a row up (-1) or down (1); the first row does not move up, nor the last one down."""
        index = self._rows.index(row)
        target = index + step
        if not 0 <= target < len(self._rows):
            return
        self._rows[index], self._rows[target] = self._rows[target], self._rows[index]
        before = self._rows[target - 1].box if target > 0 else None
        self.rows_box.reorder_child_after(self._rows[target].box, before)
        self._notify()

    def _enter(self, row: _Row) -> None:
        """Enter in a row: the cursor goes to the next row, and below the last one that has text there is a new row."""
        index = self._rows.index(row)
        if index + 1 < len(self._rows):
            following = self._rows[index + 1].parts.entry
            if following is not None:
                following.grab_focus()
        elif row.text():
            self.add()

    def _notify(self) -> None:
        if not self._building:
            self.on_change(self.rows())


class SwitchList(Gtk.Box):
    """A switch for each of some things: its name, what it is, and (as a tooltip) more of it. ``items`` are (name, what it is,
    tooltip); ``off`` are the names that are switched off. ``on_change`` is called with the names that are off, in the order of the
    items, behind the names of ``off`` that no item has: a name that is not on the list stays switched off."""

    def __init__(self, items: Sequence[Tuple[str, str, str]], off: Iterable[str], on_change: Callable[[List[str]], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.on_change = on_change
        self.add_css_class("ogmkdev-switches")
        off = list(off)
        names = [name for name, _what, _more in items]
        self._unknown = [name for name in off if name not in names]
        self._names = names
        self.switches: List[Gtk.Switch] = []
        for name, what, more in items:
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            switch = Gtk.Switch(active=name not in off, valign=Gtk.Align.CENTER)
            switch.connect("notify::active", lambda _switch, _spec: self._changed())
            label = Gtk.Label(label=name, xalign=0, width_chars=12)
            label.add_css_class("monospace")
            description = Gtk.Label(label=what, xalign=0, hexpand=True)
            description.add_css_class("dim-label")
            line.append(switch)
            line.append(label)
            line.append(description)
            if more:
                line.set_tooltip_text(more)
            self.append(line)
            self.switches.append(switch)

    def off(self) -> List[str]:
        """The names that are switched off now."""
        return self._unknown + [name for name, switch in zip(self._names, self.switches, strict=True) if not switch.get_active()]

    def _changed(self) -> None:
        self.on_change(self.off())


class Segmented(Gtk.Box):
    """A few short choices as buttons side by side, one of them down. ``on_change`` is called with the choice the person made.
    ``get_selected`` and ``set_selected`` work on the position of the choice, as those of ``Gtk.DropDown`` do (and ``set_selected``
    changes the choice as a click does); ``select`` chooses by the choice itself and calls nothing."""

    def __init__(self, choices: Sequence[str], selected: str, on_change: Callable[[str], None],
                 labels: Optional[Mapping[str, str]] = None) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.choices = list(choices)
        self.on_change = on_change
        self.add_css_class("linked")
        self.add_css_class("ogmkdev-segmented")
        self._quiet = False
        self.buttons: List[Gtk.ToggleButton] = []
        for choice in self.choices:
            button = Gtk.ToggleButton(label=(labels or {}).get(choice, choice))
            if self.buttons:
                button.set_group(self.buttons[0])
            button.connect("toggled", self._toggled, choice)
            self.append(button)
            self.buttons.append(button)
        self.select(selected if selected in self.choices else (self.choices[0] if self.choices else ""))

    def _toggled(self, button: Gtk.ToggleButton, choice: str) -> None:
        if button.get_active() and not self._quiet:
            self.on_change(choice)

    def get_selected(self) -> int:
        """The position of the chosen button; ``Gtk.INVALID_LIST_POSITION`` when none is."""
        for index, button in enumerate(self.buttons):
            if button.get_active():
                return index
        return Gtk.INVALID_LIST_POSITION

    def set_selected(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].set_active(True)

    def selected(self) -> str:
        """The chosen choice, "" when none is."""
        index = self.get_selected()
        return self.choices[index] if index < len(self.choices) else ""

    def select(self, choice: str) -> None:
        """Puts the choice down without calling ``on_change`` (what a change of the settings does)."""
        if choice not in self.choices:
            return
        self._quiet = True
        try:
            self.buttons[self.choices.index(choice)].set_active(True)
        finally:
            self._quiet = False


class StylePreview(Gtk.Box):
    """A TODO keyword as the editor shows it: in a comment, with the text colour, the background colour and the flags of its style.
    ``show_style`` takes the six values of the style; the settings dialog calls it again whenever one of them changes."""

    def __init__(self, sample: str) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.sample = sample
        self.add_css_class("ogmkdev-style-preview")
        self.label = Gtk.Label(xalign=0, use_markup=True)
        self.label.set_margin_top(4)
        self.label.set_margin_bottom(4)
        self.append(self.label)
        self.markup = ""
        self.show_style("#000000", "#FFFFFF", False, False, False, False)

    def show_style(self, colour: str, background: str, bold: bool, italic: bool, underline: bool, strike: bool) -> str:
        """Shows the keyword with the style; returns the markup it shows."""
        word = GLib.markup_escape_text(self.sample)
        attributes = f'foreground="{colour}" background="{background}"'
        if bold:
            attributes += ' weight="bold"'
        if italic:
            attributes += ' style="italic"'
        if underline:
            attributes += ' underline="single"'
        if strike:
            attributes += ' strikethrough="true"'
        self.markup = (f'<span font_family="monospace" alpha="60%"># </span>'
                       f'<span font_family="monospace" {attributes}> {word} </span>'
                       f'<span font_family="monospace" alpha="60%"> write the test</span>')
        self.label.set_markup(self.markup)
        return self.markup
