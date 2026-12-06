"""Structure and inspection in the frame: the Structure tab, and the context menu of an element.

* The Structure tab shows the elements of an XML, SVG or HTML file as a tree (tag, id, class), and the outline of
  a JavaScript or TypeScript file (its classes with their methods, accessors and fields, its functions, variables,
  and in TypeScript its interfaces, type aliases, enums and namespaces). A row opens its line.
* Ctrl+right-click in the editor, on an element (in a tag or in its text), opens a menu with the element's
  CSS selectors and XPath expressions (unique, explicit, implicit, full), its id, class and tag, and its
  location. A click copies the entry to the clipboard. A plain right-click keeps the normal menu.

The element parts apply to markup files only: not to PHP files (also those with HTML in them), and not when
the setting ``ogmkdev_markup_inspection`` is ``off``; see :meth:`StructureMixin._markup_enabled`.
"""

from __future__ import annotations

import os
from typing import List, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import injection, languages, markup, outline, selectors  # noqa: E402
from ..diagnostics import JAVASCRIPT_LANGUAGES  # noqa: E402
from .menus import menu_path  # noqa: E402
from .panels import _scrolled  # noqa: E402

MARKUP_LANGUAGES = markup.MARKUP_LANGUAGES
STRUCTURE_HINT = f"Open an XML, SVG, HTML, JavaScript or TypeScript file ({menu_path('show-structure')})."
XML_MENU_SLOTS = 24  # the menu entries are actions xml-copy-0 .. xml-copy-23


class StructureMixin:
    """Window methods; uses ``left``, ``open_file``, ``area``, ``editors``, ``_settings_for``, ``set_status``."""

    _structure_key: Optional[tuple] = None
    _xml_texts: List[str] = []

    # ----------------------------------------------------------- the Structure tab

    def _build_structure(self) -> None:
        self.structure_store = Gtk.TreeStore(str, str, int, int)  # label, path, line, column
        self.structure_view = Gtk.TreeView(model=self.structure_store)
        self.structure_view.set_headers_visible(False)
        self.structure_view.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), text=0))
        self.structure_view.connect("row-activated", self._on_structure_activated)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.structure_hint = Gtk.Label(label=STRUCTURE_HINT,
                                        xalign=0, wrap=True)
        box.append(self.structure_hint)
        box.append(_scrolled(self.structure_view))
        self.structure_box = box
        self.add_tool("structure", box)

    def show_structure(self) -> None:
        path = self.area.current_path()
        self.refresh_structure(path)
        self.show_tool("structure")

    def _markup_enabled(self, path: Optional[str], mode: Optional[str] = None) -> bool:
        """Structure, selectors and id and file references apply to XML, SVG and HTML files only: not to
        PHP files, not to templates, and not when ``ogmkdev_markup_inspection`` is off. A part of a file that is written in
        markup (the text of a PHP heredoc named HTML) is markup whatever the file is: ``mode`` is the Howl mode of the part,
        and the answer is whether that is a markup mode."""
        if not path or not os.path.isfile(path):
            return False
        custom = self._settings_for(path).custom
        if custom.get("ogmkdev_markup_inspection", "on").strip().lower() == "off":
            return False
        if mode:
            return mode in injection.MARKUP_MODES
        detection = languages.detect(path, custom)
        return detection.template is None and detection.language in MARKUP_LANGUAGES

    def _follow_structure(self, path: Optional[str]) -> None:
        """Rebuilds the tree when the file changes (a save or another editor)."""
        if not path or not os.path.isfile(path):
            return
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            return
        if key != self._structure_key:
            # a script is parsed when its tab is shown: until then the key stays old, so the next poll asks again
            if self._outline_enabled(path) and not self._structure_visible():
                return
            self._structure_key = key
            self.refresh_structure(path)

    def refresh_structure(self, path: Optional[str]) -> None:
        self.structure_store.clear()
        if not path or not os.path.isfile(path):
            self.structure_hint.set_text(STRUCTURE_HINT)
            return
        if self._outline_enabled(path):
            self._refresh_outline(path)
            return
        if not self._markup_enabled(path):
            self.structure_hint.set_text(f"{os.path.basename(path)}: the XML and HTML inspection is off here")
            return
        detection = languages.detect(path, self._settings_for(path).custom)
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        found, error = markup.collect(text, html=detection.language == "html")
        parents = {}
        for element in found:
            parent = parents.get(element.depth - 1)
            iterator = self.structure_store.append(parent, [markup.label(element), path, element.line,
                                                            element.column])
            parents[element.depth] = iterator
        self.structure_view.expand_all()
        note = f" · not well-formed: {error}" if error else ""
        self.structure_hint.set_text(f"{len(found)} element(s) in {os.path.basename(path)}{note}")

    def _outline_enabled(self, path: Optional[str]) -> bool:
        """The outline applies to JavaScript and TypeScript files, not to templates."""
        if not path or not os.path.isfile(path):
            return False
        detection = languages.detect(path, self._settings_for(path).custom)
        return detection.template is None and detection.language in JAVASCRIPT_LANGUAGES

    def _structure_visible(self) -> bool:
        return self.tool_on_top("structure")

    def _refresh_outline(self, path: str) -> None:
        detection = languages.detect(path, self._settings_for(path).custom)
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        items, error = outline.script_outline(text, typed=detection.language in ("typescript", "tsx"),
                                              jsx=detection.language != "typescript")
        self._fill_outline(path, items)
        self.structure_view.expand_all()
        name = os.path.basename(path)
        if error:
            self.structure_hint.set_text(f"{name}: no outline, {error}")
        else:
            self.structure_hint.set_text(f"{outline.count(items)} declaration(s) in {name}")

    def _fill_outline(self, path: str, items, parent=None) -> None:
        for item in items:
            iterator = self.structure_store.append(parent, [item.label, path, item.line, item.column])
            self._fill_outline(path, item.children, iterator)

    def _on_structure_activated(self, _view, path, _column) -> None:
        row = self.structure_store[self.structure_store.get_iter(path)]
        self.open_file(row[1], row[2], row[3])

    # ----------------------------------------------------------- the element menu (Ctrl+right-click)

    def _install_xml_menu(self) -> None:
        for slot in range(XML_MENU_SLOTS):
            action = Gio.SimpleAction.new(f"xml-copy-{slot}", None)
            action.connect("activate", lambda _a, _p, s=slot: self._copy_xml(s))
            self.add_action(action)
        self._xml_popover = Gtk.PopoverMenu.new_from_model(Gio.Menu())
        self._xml_popover.set_parent(self.area.root)
        self._xml_popover.set_has_arrow(False)

    def _copy_xml(self, slot: int) -> None:
        if slot >= len(self._xml_texts):
            return
        text = self._xml_texts[slot]
        provider = Gdk.ContentProvider.new_for_bytes("text/plain;charset=utf-8",
                                                     GLib.Bytes.new(text.encode("utf-8")))
        Gdk.Display.get_default().get_clipboard().set_content(provider)
        self.set_status(f"copied to the clipboard: {text}")

    def show_xml_menu(self, x: float, y: float) -> None:
        """The menu for the element under the cursor, at the pointer (x, y) of the editor area."""
        status = self.editors.status()
        if not status:
            self.set_status("no editor has the focus")
            return
        path = status["path"]
        here = status.get("here") or status.get("mode") or ""
        part = here if here and here != status.get("mode") else None  # the mode of a part in another language
        if not self._markup_enabled(path, part):
            self.set_status(f"the XML and HTML inspection is off for {os.path.basename(path)}")
            return
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        line, column, first_line = status["line"], status["column"], 1
        if part:
            # the element of the part that the cursor is in: the text of the part (its PHP made names) is the document
            offset = sum(len(row) + 1 for row in text.split("\n")[:line - 1]) + column - 1
            region = injection.region_at(injection.regions(text, status.get("mode") or "php", holes=True), offset)
            if region is None or region.mode != part:
                self.set_status("no element at the cursor: the part of the file here is not in markup")
                return
            text, line, first_line = region.text(text), line - region.line + 1, region.line
            html = part == "html"
        else:
            html = languages.detect(path, self._settings_for(path).custom).language == "html"
        found, _error = markup.collect(text, html=html)
        element = markup.element_at(found, text, line, column)
        if element is None:
            self.set_status("no element at the cursor: place it in a tag or inside the element's text")
            return
        location = f"{os.path.basename(path)}:{element.line + first_line - 1}:{element.column}"
        model = Gio.Menu()
        self._xml_texts = []
        for label_text, copied in selectors.menu_items(found, element.index, location)[:XML_MENU_SLOTS]:
            slot = len(self._xml_texts)
            self._xml_texts.append(copied)
            model.append(label_text, f"win.xml-copy-{slot}")
        self._xml_popover.set_menu_model(model)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        self._xml_popover.set_pointing_to(rect)
        self._xml_popover.popup()
