"""The settings dialog: the categories as a tree on the left (as deep as the schema goes), a search field above it, and
on the right the settings of the selected category, or of the search. Each setting has its control, its key and a
reset to its default. The values are edited in an OtherSettings model; Save writes them to the EditorConfig file of
the scope. A value that is not valid is refused by the model, and the dialog says why; the old value stays.

How a setting is shown is its UI reference (``settings.ui_of``: the one it names, or the one its SettingsTyp has): a switch, buttons side
by side, a drop-down, a spin button, a colour button, a text line, or a list as rows with "Add row" (``setting_controls.py``). The
references are known by name in ``UI_TYPES``, and ``register_ui`` teaches the dialog a new one, for a setting or for a ``Panel``. A
panel is a part of a category that is no setting: the explorer of the project's folders (``ogmkdev/frame/explorer.py``) stands at
the top of File Tree in the project settings, a click on a folder sets its role or ignores it, and the settings of the folders below
it (the folder lists, the rules, the ignored folders) change with it, as they do when their rows are edited. The preview of a TODO
style stands above its six settings and follows them.

Failures are return values (see ogmkdev.outcome). Nothing here returns None: a missing value is read as its default.
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple, Union

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .. import folderconfig, langpages, templates  # noqa: E402
from .. import settings as settings_module  # noqa: E402
from ..othersettings import PreStoredSettings  # noqa: E402
from ..outcome import Failure  # noqa: E402
from ..settings import (ATTACHED_KEY, Panel, Setting, SettingsStore, build_model, category_tree, choice_label,  # noqa: E402
                        folder_list, folders_text, in_category, in_scope, model_text, model_values, page_order, panels_in,
                        rows_of, search, set_model_text, text_of_rows, ui_of)
from .explorer import FolderExplorer  # noqa: E402
from .panels import _scrolled  # noqa: E402
from .setting_controls import (ConnectionRow, ListEditor, PairRow, RuleRow, Segmented, StylePreview, SwitchList, TemplateRow,  # noqa: E402
                               TextRow, icon_button)

DIM_CSS = "dim-label"
Row = Tuple[Setting, Gtk.Widget, Gtk.Button]


class UiType(NamedTuple):
    """A UI reference the dialog knows: ``build(dialog, setting)`` makes the control of a setting (or of a panel), and a ``wide`` one
    sits below the label and takes the width of the page (a list, the explorer) instead of standing beside it."""

    build: Callable[["SettingsDialog", Union[Setting, Panel]], Gtk.Widget]
    wide: bool = False


UI_TYPES: Dict[str, UiType] = {}


def register_ui(name: str, build: Callable[["SettingsDialog", Union[Setting, Panel]], Gtk.Widget], wide: bool = False) -> None:
    """Teaches the dialog a UI reference: a setting (``Setting.ui``) or a panel (``Panel.ui``) that names it is shown with the control
    ``build`` makes. ``build`` reads what the setting holds with ``dialog.text_of(setting)`` and reports what the person chose with
    ``dialog.changed(setting, text)``; a name that is registered again is replaced."""
    UI_TYPES[name] = UiType(build, wide)


def colour_of(text: str) -> Gdk.RGBA:
    """The colour of a "#RRGGBB" text, for the colour picker."""
    colour = Gdk.RGBA()
    colour.parse(text)
    return colour


def text_of_colour(colour: Gdk.RGBA) -> str:
    """The "#RRGGBB" text of a colour the picker chose."""
    return "#%02X%02X%02X" % (round(colour.red * 255), round(colour.green * 255), round(colour.blue * 255))


def _colour_button() -> Gtk.Widget:
    if hasattr(Gtk, "ColorDialogButton"):
        return Gtk.ColorDialogButton.new(Gtk.ColorDialog())
    return Gtk.ColorButton()  # the colour button of the older GTK 4 versions


class SettingsDialog(Gtk.Window):
    """The dialog for one scope: "global" (Preferences) or "project" (the project's .editorconfig)."""

    def __init__(self, parent: Gtk.Window, store: SettingsStore, scope: str, select: str,
                 on_saved: Callable[[Dict[str, str]], None]) -> None:
        super().__init__(title="Preferences" if scope == "global" else "Project Settings",
                         transient_for=parent, modal=True)
        self.set_default_size(860, 580)
        self.store = store
        self.scope = scope
        self.on_saved = on_saved
        values = store.read(scope)  # every section of the scope's file: a PHP setting lives in its own section
        self.model: PreStoredSettings = build_model(values)
        self._opened: Dict[str, str] = model_values(self.model)  # the values the scope held when the dialog opened
        self._rows: Dict[str, Row] = {}
        self._category = ""
        self._mode = getattr(parent, "mode", "light")
        self._explorer: Optional[FolderExplorer] = None  # made when its panel is first shown: only the project has folders
        self._followers: Dict[str, List[Callable[[], None]]] = {}  # what shows a setting follows it (the panels of the page)

        self.search = Gtk.SearchEntry(placeholder_text="Search settings")
        self.search.set_margin_start(8)
        self.search.set_margin_end(8)
        self.search.set_margin_top(8)
        self.search.connect("search-changed", lambda *_args: self._show_page())
        self.tree_store = Gtk.TreeStore(str, str)  # the category name, its path
        self._fill_tree(category_tree(), None)
        self.tree = Gtk.TreeView(model=self.tree_store)
        self.tree.set_headers_visible(False)
        self.tree.append_column(Gtk.TreeViewColumn("Category", Gtk.CellRendererText(), text=0))
        self.tree.expand_all()
        self.tree.get_selection().connect("changed", self._on_category_selected)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        left.append(self.search)
        left.append(_scrolled(self.tree))

        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.page.set_margin_start(12)
        self.page.set_margin_end(12)
        self.page.set_margin_top(10)
        self.heading = Gtk.Label(xalign=0)
        self.heading.add_css_class("title-3")
        self.message = Gtk.Label(xalign=0, wrap=True)
        self.message.add_css_class(DIM_CSS)
        self.page.append(self.heading)
        self.page.append(self.message)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_start_child(left)
        paned.set_end_child(_scrolled(self.page))
        paned.set_position(230)
        paned.set_vexpand(True)

        cancel = Gtk.Button(label="Cancel")
        save = Gtk.Button(label="Save")
        save.add_css_class("suggested-action")
        cancel.connect("clicked", lambda *_args: self.destroy())
        save.connect("clicked", lambda *_args: self._save_and_close())
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        buttons.set_halign(Gtk.Align.END)
        buttons.set_margin_bottom(8)
        buttons.set_margin_end(8)
        buttons.append(cancel)
        buttons.append(save)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(paned)
        box.append(buttons)
        self.set_child(box)
        self.select_category(select)

    # ------------------------------------------------------------ the tree

    def _fill_tree(self, nodes: List[Dict[str, object]], parent: Optional[Gtk.TreeIter]) -> None:
        for node in nodes:
            iterator = self.tree_store.append(parent, [str(node["name"]), str(node["path"])])
            self._fill_tree(node["children"], iterator)  # type: ignore[arg-type]

    def select_category(self, path: str) -> None:
        """Selects the category with this path; the first category when no category has it."""
        found: List[Tuple[str, Gtk.TreeIter]] = []

        def visit(model: Gtk.TreeModel, _tree_path: Gtk.TreePath, iterator: Gtk.TreeIter) -> bool:
            found.append((str(model[iterator][1]), iterator.copy()))
            return False

        self.tree_store.foreach(visit)
        if not found:
            self._category = ""
            self._show_page()
            return
        chosen = found[0][1]
        for row_path, iterator in found:
            if row_path == path:
                chosen = iterator
                break
        self.tree.get_selection().select_iter(chosen)

    def _on_category_selected(self, selection: Gtk.TreeSelection) -> None:
        model, iterator = selection.get_selected()
        self._category = str(model[iterator][1]) if iterator is not None else ""
        self.search.set_text("")
        self._show_page()

    # ------------------------------------------------------------ the page

    def _shown_settings(self) -> Tuple[str, List[Setting]]:
        """The heading and the settings the page shows: the search results, or the selected category with all its
        sub-categories."""
        query = self.search.get_text().strip()
        if query:
            return f"Search: {query}", [s for s in search(query) if in_scope(s, self.scope)]
        if not self._category:
            return "Preferences", []
        return self._category, [s for s in settings_module.SCHEMA
                                if in_category(s, self._category) and in_scope(s, self.scope)]

    def _show_page(self) -> None:
        heading, shown = self._shown_settings()
        self.heading.set_text(heading)
        self._rows = {}
        child = self.page.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            if child is not self.heading and child is not self.message:
                self.page.remove(child)
            child = following
        self._followers = {}
        searching = bool(self.search.get_text().strip())
        panels = [] if searching or not self._category else panels_in(self._category, self.scope)
        for item in page_order(shown, panels):
            self.page.append(self._panel_for(item) if isinstance(item, Panel) else self._row_for(item))
        self.message.set_text("" if shown else "No setting matches.")

    def _row_for(self, setting: Setting) -> Gtk.Widget:
        ui = self._ui_type(setting)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.set_hexpand(True)
        label = Gtk.Label(label=setting.label, xalign=0, wrap=True)
        key = Gtk.Label(label=self._key_text(setting), xalign=0)
        key.add_css_class(DIM_CSS)
        text.append(label)
        text.append(key)
        control = ui.build(self, setting)
        reset = Gtk.Button.new_from_icon_name("edit-undo-symbolic")
        reset.add_css_class("flat")
        reset.set_valign(Gtk.Align.CENTER)
        reset.set_tooltip_text(f"Reset to the default: {setting.default}")
        reset.connect("clicked", lambda *_args: self._reset(setting.key))
        if ui.wide:  # the label and the reset button on top, the control below them, as wide as the page
            head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            head.append(text)
            head.append(reset)
            line = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            line.append(head)
            line.append(control)
        else:
            control.set_valign(Gtk.Align.CENTER)
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            line.append(text)
            line.append(control)
            line.append(reset)
        line.set_margin_top(6)
        line.set_margin_bottom(6)
        row: Row = (setting, control, reset)
        self._rows[setting.key] = row
        self._update_reset(row)
        return line

    @staticmethod
    def _key_text(setting: Setting) -> str:
        """What the dim line below a setting says: the property of the EditorConfig file, the section of a setting that is bound to
        the files of a language, and the category."""
        where = f" in [{setting.section}]" if setting.section != "*" else ""
        name = setting.name.rstrip("_") if setting.kind == "templates" else setting.name
        return f"{name}{where}   {setting.group}"

    def _panel_for(self, panel: Panel) -> Gtk.Widget:
        """What a panel shows: the control of its UI reference (the panel is not a setting: it has no row and no reset)."""
        ui = UI_TYPES.get(panel.ui)
        if ui is None:
            return Gtk.Label(label=f"{panel.label} ({panel.ui}: no such UI)", xalign=0)
        return ui.build(self, panel)

    @staticmethod
    def _ui_type(setting: Setting) -> UiType:
        """The UI of a setting: the registered one it names or its type has; one that is not registered is the type's."""
        found = UI_TYPES.get(ui_of(setting))
        return found if found is not None else UI_TYPES[ui_of(replace(setting, ui=""))]

    def text_of(self, setting: Setting) -> str:
        """What the dialog holds for a setting now (the text its file would get): what a UI reference reads to show it."""
        return model_text(self.model, setting)

    def changed(self, setting: Setting, text: str) -> None:
        """What a UI reference reports: the person chose this text for the setting."""
        self._changed(setting, text)

    def follow(self, key: str, update: Callable[[], None]) -> None:
        """Calls ``update`` whenever the setting ``key`` changes, as long as the page is shown (a panel follows its settings)."""
        self._followers.setdefault(key, []).append(update)

    # ------------------------------------------------------------ the UI references

    def _ui_switch(self, setting: Setting) -> Gtk.Widget:
        """A switch: a bool (true, false) or a choice that is on or off."""
        words = ("on", "off") if setting.kind == "choice" else ("true", "false")
        switch = Gtk.Switch(active=self.text_of(setting) == words[0])
        switch.connect("notify::active", lambda widget, _p: self._changed(setting, words[0 if widget.get_active() else 1]))
        return switch

    def _ui_check(self, setting: Setting) -> Gtk.Widget:
        check = Gtk.CheckButton(active=self.text_of(setting) == "true")
        check.connect("toggled", lambda widget: self._changed(setting, "true" if widget.get_active() else "false"))
        return check

    def _ui_spin(self, setting: Setting) -> Gtk.Widget:
        spin = Gtk.SpinButton.new_with_range(0, 100000, 1)
        spin.set_value(float(self.text_of(setting)))
        spin.connect("value-changed", lambda widget: self._changed(setting, str(int(widget.get_value()))))
        return spin

    def _ui_dropdown(self, setting: Setting) -> Gtk.Widget:
        current, choices = self.text_of(setting), list(setting.choices)
        dropdown = Gtk.DropDown.new_from_strings([choice_label(choice) for choice in choices])
        dropdown.set_selected(choices.index(current) if current in choices else 0)
        dropdown.connect("notify::selected", lambda widget, _p: self._dropdown_changed(setting, choices, widget))
        return dropdown

    def _dropdown_changed(self, setting: Setting, choices: List[str], dropdown: Gtk.DropDown) -> None:
        selected = dropdown.get_selected()
        if selected < len(choices):
            self._changed(setting, choices[selected])

    def _ui_segmented(self, setting: Setting) -> Gtk.Widget:
        """A few short choices as buttons side by side."""
        choices = list(setting.choices)
        return Segmented(choices, self.text_of(setting), lambda choice: self._changed(setting, choice),
                         {choice: choice_label(choice) for choice in choices})

    def _ui_colour(self, setting: Setting) -> Gtk.Widget:
        button = _colour_button()
        button.set_rgba(colour_of(self.text_of(setting)))
        button.connect("notify::rgba", lambda widget, _p: self._changed(setting, text_of_colour(widget.get_rgba())))
        return button

    def _ui_entry(self, setting: Setting) -> Gtk.Widget:
        entry = Gtk.Entry(text=self.text_of(setting), hexpand=True)
        entry.set_width_chars(28)
        entry.connect("changed", lambda widget: self._changed(setting, widget.get_text()))
        return entry

    def _rows_control(self, setting: Setting, kind: Optional[object], ordered: bool = False,
                      add_label: str = "Add row") -> Gtk.Widget:
        """A list of the setting as rows of ``kind``: every change puts all rows into the model as the text the file keeps."""
        return ListEditor(rows_of(setting, self.text_of(setting)),
                          lambda rows: self._changed(setting, text_of_rows(setting, rows)), kind,  # type: ignore[arg-type]
                          add_label=add_label, ordered=ordered)

    def _ui_rows(self, setting: Setting) -> Gtk.Widget:
        """A list of names (folders, patterns): a line of text for each, and "Add row"."""
        return self._rows_control(setting, TextRow("folder name" if setting.key.endswith("_roots") else "name or pattern"))

    def _ui_rules(self, setting: Setting) -> Gtk.Widget:
        """The folder rules: a name and a role for each row, in the order they are tried (the first that fits wins)."""
        return self._rows_control(setting, RuleRow(setting.choices, choice_label, "folder name or pattern"), ordered=True)

    def _ui_connections(self, setting: Setting) -> Gtk.Widget:
        """The machines of the Staging tool: a name and the address of the Podman socket for each, and "Add a machine". A row that is no
        connection (a password in it, a name twice) is not taken into the settings: the line under the page says why."""
        return self._rows_control(setting, ConnectionRow(), add_label="Add a machine")

    def _ui_pairs(self, setting: Setting) -> Gtk.Widget:
        """The TODO keywords: a keyword and a priority for each row."""
        return self._rows_control(setting, PairRow("keyword"))

    def _ui_templates(self, setting: Setting) -> Gtk.Widget:
        """The code templates of a language (or of every one): a trigger and a body of several lines for each, and "Add a template"."""
        return self._rows_control(setting, TemplateRow(), add_label="Add a template")

    def _ui_builtins(self, setting: Setting) -> Gtk.Widget:
        """The built-in code templates of the language of a page: a switch for each, on or off. What is off is the list of the setting."""
        page = langpages.PAGES_BY_KEY[setting.of]
        items = [(item.trigger, item.description, item.body)
                 for item in templates.builtin_for(page.language, page.dialect, page.layer)]
        return SwitchList(items, rows_of(setting, self.text_of(setting)),
                          lambda off: self._changed(setting, text_of_rows(setting, off)))

    def _ui_explorer(self, panel: Panel) -> Gtk.Widget:
        """The explorer of the project's folders. It is made once, when it is first shown, and kept for the pages after it."""
        if self._explorer is None:
            self._explorer = FolderExplorer(self._explorer_folders, self._folder_texts, self._set_texts, self._mode)
        return self._explorer

    def _ui_textstyle(self, panel: Panel) -> Gtk.Widget:
        """The preview of a TODO style, beside the words "How it looks"; it follows the six settings of the style."""
        preview = StylePreview(panel.sample)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        line.set_margin_top(6)
        line.set_margin_bottom(6)
        caption = Gtk.Label(label=panel.label, xalign=0, hexpand=True)
        line.append(caption)
        line.append(preview)

        def update() -> None:
            colour, background, bold, italic, underline, strike = (self.model.get(key) for key in panel.members)
            if not isinstance(colour, Failure) and not isinstance(background, Failure):
                preview.show_style(colour, background, bool(bold), bool(italic), bool(underline), bool(strike))

        update()
        for key in panel.members:
            self.follow(key, update)
        return line

    def _ui_folders(self, setting: Setting) -> Gtk.Widget:
        return self._folders_control(setting)

    def _folders_control(self, setting: Setting) -> Gtk.Widget:
        """The attached folders as rows: the folder (dimmed when it does not exist), a button that removes it, and a button
        that attaches another one. Every change puts all rows into the model as one text, the folders relative to the
        project folder. A folder that does not exist stays in the list; it is attached again once it is back."""
        folders: List[str] = folder_list(model_text(self.model, setting))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        def row(number: int, folder: str) -> Gtk.Widget:
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            label = Gtk.Label(label=folder, xalign=0, hexpand=True)
            if not os.path.isdir(os.path.join(self.store.project_dir, folder)):
                label.add_css_class(DIM_CSS)
                label.set_tooltip_text("This folder does not exist: it is attached again once it does")
            delete = icon_button("list-remove-symbolic", "Remove this folder")
            delete.connect("clicked", lambda _button: remove(number))
            line.append(label)
            line.append(delete)
            return line

        def redraw() -> None:
            child = rows_box.get_first_child()
            while child is not None:
                following = child.get_next_sibling()
                rows_box.remove(child)
                child = following
            for number, folder in enumerate(folders):
                rows_box.append(row(number, folder))

        def changed() -> None:
            self._changed(setting, folders_text(folders))
            redraw()

        def remove(number: int) -> None:
            del folders[number]
            changed()

        attach = Gtk.Button(label="Attach a folder...")
        attach.set_halign(Gtk.Align.START)
        attach.connect("clicked", lambda _button: self._attach_folder(folders, changed))
        redraw()
        box.append(rows_box)
        box.append(attach)
        return box

    def _attach_folder(self, folders: List[str], changed: Callable[[], None]) -> None:
        """Asks for a folder and attaches it, kept relative to the project folder. The project folder itself is not
        attached again, and a folder that is attached already is not listed twice."""
        native = Gtk.FileChooserNative.new("Attach a folder", self, Gtk.FileChooserAction.SELECT_FOLDER, "Attach",
                                           "Cancel")
        self._folder_native = native  # kept until the dialog answers

        def answered(dialog, response) -> None:
            if response == Gtk.ResponseType.ACCEPT and dialog.get_file() is not None:
                relative = os.path.relpath(dialog.get_file().get_path(), self.store.project_dir)
                if relative != "." and relative not in folders:
                    folders.append(relative)
                    changed()
            self._folder_native = None

        native.connect("response", answered)
        native.show()

    def _update_reset(self, row: Row) -> None:
        setting, _control, reset = row
        reset.set_sensitive(model_text(self.model, setting) != setting.default)

    # ------------------------------------------------------------ the explorer

    def _explorer_folders(self) -> List[str]:
        """The folders the explorer shows: the project folder, and the folders attached to it (the attached folders of the settings
        as they are now in the dialog) that exist."""
        project = os.path.abspath(self.store.project_dir)
        folders = [project]
        for item in folder_list(model_text(self.model, settings_module.SETTINGS_BY_KEY[ATTACHED_KEY])):
            folder = os.path.normpath(os.path.join(project, item))
            if os.path.isdir(folder) and folder not in folders:
                folders.append(folder)
        return folders

    def _folder_texts(self) -> Dict[str, str]:
        """The texts of the settings the folders are made of, as the dialog holds them now."""
        return {key: model_text(self.model, settings_module.SETTINGS_BY_KEY[key]) for key in folderconfig.KEYS}

    def _set_texts(self, values: Dict[str, str]) -> None:
        """What the explorer writes: the new texts of some settings of the folders. A list of the page that shows one follows."""
        for key, text in values.items():
            setting = settings_module.SETTINGS_BY_KEY[key]
            self._changed(setting, text)
            row = self._rows.get(key)
            if row is not None and isinstance(row[1], ListEditor):
                row[1].set_rows(rows_of(setting, text))

    def _explorer_follows(self, key: str) -> None:
        """The explorer shows what the settings say: it follows a change of the settings of the folders, however it was made (typed,
        reset, or chosen in the explorer), and of the attached folders."""
        if self._explorer is None:
            return
        if key == ATTACHED_KEY:
            self._explorer.reload()
        elif key in folderconfig.KEYS:
            self._explorer.refresh()

    # ------------------------------------------------------------ changes

    def _changed(self, setting: Setting, text: str) -> None:
        result = set_model_text(self.model, setting, text)
        if isinstance(result, Failure):
            self.message.set_text(str(result))
            return
        self.message.set_text("")
        if setting.key in self._rows:
            self._update_reset(self._rows[setting.key])
        self._explorer_follows(setting.key)
        for follower in list(self._followers.get(setting.key, ())):
            follower()

    def _reset(self, key: str) -> None:
        setting = settings_module.SETTINGS_BY_KEY[key]
        self._changed(setting, setting.default)
        self._show_page()  # the page is built again, so every control shows the default

    def shown_keys(self) -> List[str]:
        """The keys of the settings the page shows now, in page order."""
        return list(self._rows)

    # ------------------------------------------------------------ saving

    def values(self) -> Dict[str, str]:
        """The text of every setting as the dialog holds it."""
        return model_values(self.model)

    def save(self) -> None:
        """Writes the values that changed since the dialog opened to the scope's EditorConfig file, and reports all
        values. A value that did not change is not written, so saving without a change creates no file."""
        values = self.values()
        changed = {key: text for key, text in values.items() if text != self._opened[key]}
        self.store.apply(self.scope, changed)
        self.on_saved(values)

    def _save_and_close(self) -> None:
        self.save()
        self.destroy()


for _name, _build, _wide in (
        ("switch", SettingsDialog._ui_switch, False), ("check", SettingsDialog._ui_check, False),
        ("spin", SettingsDialog._ui_spin, False), ("dropdown", SettingsDialog._ui_dropdown, False),
        ("segmented", SettingsDialog._ui_segmented, False), ("colour", SettingsDialog._ui_colour, False),
        ("entry", SettingsDialog._ui_entry, False), ("rows", SettingsDialog._ui_rows, True),
        ("rules", SettingsDialog._ui_rules, True), ("pairs", SettingsDialog._ui_pairs, True),
        ("connections", SettingsDialog._ui_connections, True),
        ("folders", SettingsDialog._ui_folders, True), ("explorer", SettingsDialog._ui_explorer, True),
        ("textstyle", SettingsDialog._ui_textstyle, True), ("templates", SettingsDialog._ui_templates, True),
        ("builtins", SettingsDialog._ui_builtins, True)):
    register_ui(_name, _build, _wide)  # type: ignore[arg-type]
