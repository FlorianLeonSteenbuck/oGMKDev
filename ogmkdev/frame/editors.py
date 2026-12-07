"""The editor area of the frame: panes (Gtk.Notebook) split right, down, into four or six; every
tab is one Howl editor (see howl.py). A file that is already open is shown in its tab again."""

from __future__ import annotations

import itertools
import os
from typing import Dict, List, Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import langcolors  # noqa: E402

TAB_CLASS = "ogmkdev-tab"                 # the box that is the tab of a file: its name and its close button
PANE_CLASS = "ogmkdev-editor-pane"        # a pane of the editor area: its tabs are the ones of files, and are striped by language
_AREAS = itertools.count(1)               # one number for every editor area: the tabs of a window are not dropped into another window


class Slot(Gtk.Box):
    """A place in the layout that holds one child: a pane or a split (Gtk.Paned)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.content: Optional[Gtk.Widget] = None

    def detach(self) -> None:
        """Takes the child out of the slot (it can then be put into another slot)."""
        if self.content is not None:
            self.remove(self.content)
            self.content = None

    def set_content(self, widget: Gtk.Widget) -> None:
        self.detach()
        self.content = widget
        widget.set_hexpand(True)
        widget.set_vexpand(True)
        self.append(widget)


class EditorArea:
    def __init__(self, frame) -> None:
        self.frame = frame
        self.root = Slot()
        self.panes: List[Gtk.Notebook] = []
        self.pages: Dict[Gtk.Widget, Optional[str]] = {}   # Howl page widget -> file path
        self.labels: Dict[Gtk.Widget, Gtk.Label] = {}      # Howl page widget -> the name on its tab
        self.tabs: Dict[Gtk.Widget, Gtk.Box] = {}          # Howl page widget -> its tab (the box that has the name and the close button)
        self.languages: Dict[Gtk.Widget, str] = {}         # Howl page widget -> the key of the language its tab is striped with
        self.active: Optional[Gtk.Notebook] = None
        self.group = f"ogmkdev-editors-{next(_AREAS)}"     # the panes of this area: tabs are dragged between these panes only
        self._moving: Optional[Gtk.Widget] = None          # the page that moves from one pane to another (it is not closed)
        self._closing: Optional[Gtk.Widget] = None         # the page that is closed (its tab goes for good)
        self.slots: Dict[Gtk.Notebook, Slot] = {}
        first = self._new_pane()
        self.root.set_content(first)
        self.slots[first] = self.root
        self.active = first

    # ------------------------------------------------------------- panes

    def _new_pane(self) -> Gtk.Notebook:
        notebook = Gtk.Notebook()
        notebook.add_css_class(PANE_CLASS)
        notebook.set_scrollable(True)
        notebook.set_group_name(self.group)
        notebook.connect("page-removed", self._on_page_removed)
        notebook.connect("switch-page", self._on_switch_page)
        # The pane that a press (any button) or the keyboard focus comes to is the one in use. The press is looked at before the
        # editor in the pane gets it: an editor that takes the press for itself (a Howl editor does) would keep a gesture of the
        # pane from ever seeing it, and a right click in a pane that is not the active one would open things beside the wrong pane.
        click = Gtk.GestureClick()
        click.set_button(0)  # any button: a gesture listens to the primary one only unless it is told otherwise
        click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        click.connect("pressed", lambda *_: self._activate(notebook))
        notebook.add_controller(click)
        focus = Gtk.EventControllerFocus()
        focus.connect("enter", lambda *_: self._activate(notebook))
        notebook.add_controller(focus)
        self.panes.append(notebook)
        return notebook

    def _activate(self, notebook: Gtk.Notebook) -> None:
        self.active = notebook

    def _new_slot(self, content: Gtk.Widget) -> Slot:
        slot = Slot()
        slot.set_content(content)
        return slot

    def split(self, orientation: Gtk.Orientation) -> Gtk.Notebook:
        """Splits the active pane; the new pane becomes the active one."""
        base = self.active
        slot = self.slots[base]
        slot.detach()                       # the pane leaves its slot before it moves
        paned = Gtk.Paned(orientation=orientation)
        paned.set_wide_handle(True)
        base_slot = self._new_slot(base)
        new = self._new_pane()
        new_slot = self._new_slot(new)
        self.slots[base] = base_slot
        self.slots[new] = new_slot
        paned.set_start_child(base_slot)
        paned.set_end_child(new_slot)
        slot.set_content(paned)
        # the new split starts halfway (the size is only known once the window is laid out)
        def halve(orientation=orientation, paned=paned):
            if paned.get_parent() is None:  # the split was undone before it was laid out
                return False
            size = paned.get_allocated_height() if orientation == Gtk.Orientation.VERTICAL \
                else paned.get_allocated_width()
            if size > 0:
                paned.set_position(size // 2)
                return False
            return True
        GLib.timeout_add(100, halve)
        self.active = new
        return new

    def split_right(self) -> None:
        self.split(Gtk.Orientation.HORIZONTAL)

    def split_down(self) -> None:
        self.split(Gtk.Orientation.VERTICAL)

    def split_four(self) -> None:
        if len(self.panes) == 1:
            self.split_right()
            for pane in list(self.panes):
                self.active = pane
                self.split_down()

    def split_six(self) -> None:
        if len(self.panes) == 1:
            self.split_right()
            self.split_right()
            for pane in list(self.panes):
                self.active = pane
                self.split_down()

    def beside(self) -> Gtk.Notebook:
        """The pane next to the one in use: the pane that the area is split into when it has one pane (it is the active one then),
        else the next pane of the area (the first comes after the last). It is not made the active one: ``open`` does that."""
        if len(self.panes) < 2:
            return self.split(Gtk.Orientation.HORIZONTAL)
        return self.panes[(self.panes.index(self.active) + 1) % len(self.panes)]

    def close_active_pane(self) -> bool:
        """Closes the active pane (its tabs go to the neighbouring pane) when more than one pane is open."""
        return self.close_pane(self.active)

    def close_pane(self, pane: Gtk.Notebook) -> bool:
        """Closes a pane when more than one pane is open. Its tabs move to the neighbouring pane, the one that takes its place, with
        their editors: the files stay open, and a file that was shown in the pane can be opened again as the tab it is. The neighbour
        is the pane in use then, and the keyboard goes to the editor that it shows."""
        if len(self.panes) <= 1 or pane not in self.slots:
            return False
        slot = self.slots.pop(pane)
        parent = slot.get_parent()
        self.panes.remove(pane)
        pane_parent = parent if isinstance(parent, Gtk.Paned) else None
        if pane_parent is None:
            return False
        sibling = pane_parent.get_start_child() if pane_parent.get_end_child() is slot else pane_parent.get_end_child()
        neighbour = self._first_pane(sibling) or self.panes[0]
        for page in [page for page in self.pages if pane.page_num(page) >= 0]:
            self._move_page(page, pane, neighbour)
        grand = pane_parent.get_parent()
        pane_parent.set_start_child(None)
        pane_parent.set_end_child(None)
        grand_slot = grand if isinstance(grand, Slot) else None
        if grand_slot is None:
            return False
        keep = sibling
        if isinstance(keep, Slot):
            content = keep.content
            keep.content = None
            keep.remove(content)
            grand_slot.set_content(content)
            self.slots = {pane_widget: (grand_slot if s is keep else s) for pane_widget, s in self.slots.items()}
        self.active = neighbour
        GLib.idle_add(self._focus_active)  # once the pane is gone: the focus was in it, and is nowhere until it is given again
        return True

    def _first_pane(self, widget: Optional[Gtk.Widget]) -> Optional[Gtk.Notebook]:
        """The first pane in a part of the layout (a slot, a split or a pane), None when it has none."""
        if widget is None:
            return None
        if widget in self.panes:
            return widget
        if isinstance(widget, Slot):
            return self._first_pane(widget.content)
        if isinstance(widget, Gtk.Paned):
            return self._first_pane(widget.get_start_child()) or self._first_pane(widget.get_end_child())
        return None

    def _move_page(self, page: Gtk.Widget, source: Gtk.Notebook, target: Gtk.Notebook) -> None:
        """A tab moves to another pane as it is: the page, its editor and its name stay, only the pane changes. The pane that shows
        a tab keeps showing it."""
        tab = source.get_tab_label(page)
        self._moving = page  # the page leaves the pane, the file is not closed
        try:
            source.detach_tab(page)
        finally:
            self._moving = None
        target.append_page(page, tab)
        target.set_tab_reorderable(page, True)
        target.set_tab_detachable(page, True)

    def _focus_active(self) -> bool:
        page = self.current_page()
        if page is not None:
            self.frame.editors.focus(page)
        return False

    # ------------------------------------------------------------- tabs

    def open(self, path: Optional[str] = None, pane: Optional[Gtk.Notebook] = None) -> Optional[Gtk.Widget]:
        """Shows ``path`` in its tab, or opens a new Howl editor for it in the active pane. With a ``pane`` the file is shown in that
        pane: in its tab there, or, when it has none, in a new one, also while the file is open in another pane (the editors of one
        file show the one buffer, as the views of a Howl buffer do). The pane the file is shown in is the active one."""
        if path:
            for page, known in list(self.pages.items()):
                if known != path:
                    continue
                notebook = self._notebook_of(page)
                if notebook is None:  # a page that is in no pane any more is not a tab of the file
                    self._forget(page)
                    continue
                if pane is None or notebook is pane:
                    notebook.set_current_page(notebook.page_num(page))
                    self.active = notebook
                    return page
        if pane is not None:
            self.active = pane
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.set_hexpand(True)
        page.set_vexpand(True)
        if not self.frame.editors.add(page, path):
            return None
        if path:
            self.frame.publish_templates(path)
        title = os.path.basename(path) if path else "untitled"
        tab = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        tab.add_css_class(TAB_CLASS)
        self.tabs[page] = tab
        self.mark_language(page, path)
        label = Gtk.Label(label=title)
        self.labels[page] = label
        tab.append(label)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic")
        close.add_css_class("flat")
        close.connect("clicked", lambda *_: self._close_page(page))
        tab.append(close)
        notebook = self.active
        notebook.append_page(page, tab)
        notebook.set_tab_reorderable(page, True)
        notebook.set_tab_detachable(page, True)  # to another pane: they share the group of the panes
        notebook.set_current_page(notebook.page_num(page))
        self.pages[page] = path
        if path:
            # the state the file is opened in is the baseline: a save that comes before the next poll is still seen
            self.frame.track_history(path)
        return page

    def _notebook_of(self, page: Gtk.Widget) -> Optional[Gtk.Notebook]:
        for notebook in self.panes:
            if notebook.page_num(page) >= 0:
                return notebook
        return None

    def _close_page(self, page: Gtk.Widget) -> None:
        notebook = self._notebook_of(page)
        if notebook is not None:
            # Howl releases the editor while its widgets are still in the page
            self.frame.editors.close(page)
            self._closing = page
            try:
                notebook.remove_page(notebook.page_num(page))
            finally:
                self._closing = None

    def _on_switch_page(self, _notebook: Gtk.Notebook, page: Gtk.Widget, _index: int) -> None:
        """The editor of the tab that becomes current gets the keyboard focus, so Howl follows the tab. It is
        given once GTK has finished the switch: GTK would otherwise move the focus back while it works."""
        GLib.idle_add(self._focus_page, page)

    def _focus_page(self, page: Gtk.Widget) -> bool:
        self.frame.editors.focus(page)
        return False

    def _forget(self, page: Gtk.Widget) -> None:
        """The page is no tab of a file any more."""
        self.pages.pop(page, None)
        self.labels.pop(page, None)
        self.tabs.pop(page, None)
        self.languages.pop(page, None)

    def _on_page_removed(self, notebook: Gtk.Notebook, child: Gtk.Widget, _index: int) -> None:
        if child is self._moving:
            return
        if child is self._closing:
            self._after_removal(notebook, child)
        else:
            # a tab that the user dragged to another pane leaves this one before it is added to that one: what it was is known once
            # the drop is done (and a pane is not taken down in the middle of the drag that ends in it)
            GLib.idle_add(self._after_removal, notebook, child)

    def _after_removal(self, notebook: Gtk.Notebook, child: Gtk.Widget) -> bool:
        """A page left a pane: it is a closed tab when it is in no pane, else a tab that was dragged to another one (GTK shows it
        there, and the editor of the tab takes the keyboard as the tab of every page that is switched to does). A pane that has no tab
        any more goes."""
        if self._notebook_of(child) is None:
            self._forget(child)
        if notebook in self.panes and notebook.get_n_pages() == 0 and len(self.panes) > 1:
            self.close_pane(notebook)
        return False

    def rename(self, page: Gtk.Widget, path: str) -> None:
        """The editor of a page has a file now (Save As of a buffer that had none, or under another name): the page is the one of
        ``path``, and its tab says the name."""
        self.pages[page] = path
        label = self.labels.get(page)
        if label is not None:
            label.set_text(os.path.basename(path))
        self.mark_language(page, path)  # the file may be of another language under its new name
        self.frame.track_history(path)  # the state it was saved in is the baseline

    def mark_language(self, page: Gtk.Widget, path: Optional[str]) -> str:
        """The tab of a page is striped in the colour of the language of its file (the class of the language, which the style rules
        of ``ogmkdev/theme.py`` give a colour); a buffer that has no file, and plain text, have no stripe. The key of the language,
        ``text`` when it has none."""
        key = langcolors.key_of(path, self.frame._settings_for(path).custom) if path else langcolors.TEXT
        tab = self.tabs.get(page)
        known = self.languages.get(page)
        if known and known != langcolors.TEXT and tab is not None:
            tab.remove_css_class(langcolors.css_class(known))
        if key != langcolors.TEXT and tab is not None:
            tab.add_css_class(langcolors.css_class(key))
        self.languages[page] = key
        return key

    def current_page(self) -> Optional[Gtk.Widget]:
        """The tab that is shown in the active pane (its page widget), None when there is none."""
        notebook = self.active
        if notebook is None or notebook.get_n_pages() == 0:
            return None
        return notebook.get_nth_page(notebook.get_current_page())

    def current_path(self) -> Optional[str]:
        notebook = self.active
        if notebook is None or notebook.get_n_pages() == 0:
            return None
        return self.pages.get(notebook.get_nth_page(notebook.get_current_page()))

    def count(self) -> int:
        return len(self.pages)
