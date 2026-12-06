"""The GTK shell of the widgets facade: it makes the screen match the layout of ``ogmkdev.manage.widgets``.

The tool widgets of the frame sit in three notebooks, one for each side of the editor (``left``, ``bottom``, ``right``), and in
the windows a tab is torn out into. The shell owns them and does one job, ``render(layout)``: each notebook holds the shown
widgets of its side in the order of the layout with the top one selected, a side with nothing shown is closed, and a widget
that is in a window of its own has a window.

What the user does with the mouse the shell reports to the facade (``observe``, ``observe_select``), and the layout follows
without a second render:

* a tab dragged to a side or to another place of its side, or out of the frame into a window;
* a tab selected;
* a tab dropped on a **drop zone**: while a tab of a tool is dragged, every side that has no tab bar to drop it on (a side that
  is empty or closed) shows a strip at its edge of the frame. The notebook of GTK takes no drop while it is empty, so the strip
  is the place to drop, and it says which side it is.

A pinned widget has a tab that cannot be dragged away (it can be reordered within its side), and it has no strip to drop on.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from ..kit import Failure  # noqa: E402
from ..kit.widgets import SIDES, WINDOW, Layout  # noqa: E402
from ..kit.windows import Geometry, Window  # noqa: E402
from ..manage.windows import Windows  # noqa: E402

TOOL_GROUP = "ogmkdev-tools"
TOOL_WINDOW = Geometry(width=520, height=360)            # what a window of tools comes up with, until the user has chosen a size
SIDE_TITLES = {"left": "Left", "bottom": "Bottom", "right": "Right", WINDOW: "Window"}
ZONE_SIZE = {"left": 150, "right": 150, "bottom": 80}   # the thickness of the strip at the edge of the frame
RIGHT_WIDTH = 280                                        # the width the right side opens with


class DropZone(Gtk.Box):
    """The strip at the edge of the frame that a tab is dropped on to give a side (that has no tab bar yet) its first tab."""

    def __init__(self, side: str, shell: "GtkShell") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.side = side
        self.add_css_class("ogmkdev-dropzone")
        label = Gtk.Label(label=f"Drop here\n{SIDE_TITLES[side]} panel")
        label.set_justify(Gtk.Justification.CENTER)
        label.set_halign(Gtk.Align.CENTER)
        label.set_valign(Gtk.Align.CENTER)
        label.set_hexpand(True)
        label.set_vexpand(True)
        self.append(label)
        horizontal = side == "bottom"
        self.set_halign(Gtk.Align.FILL if horizontal else (Gtk.Align.START if side == "left" else Gtk.Align.END))
        self.set_valign(Gtk.Align.END if horizontal else Gtk.Align.FILL)
        if horizontal:
            self.set_size_request(-1, ZONE_SIZE[side])
        else:
            self.set_size_request(ZONE_SIZE[side], -1)
        self.set_visible(False)
        target = Gtk.DropTarget.new(Gtk.NotebookPage, Gdk.DragAction.MOVE)
        target.connect("drop", shell._zone_dropped, side)
        target.connect("enter", lambda *_: self._over(True) or Gdk.DragAction.MOVE)
        target.connect("leave", lambda *_: self._over(False))
        self.add_controller(target)

    def _over(self, over: bool) -> None:
        if over:
            self.add_css_class("over")
        else:
            self.remove_css_class("over")


class GtkShell:
    """Shows the layout of the widgets in the notebooks of the frame, and tells the facade what the user did."""

    def __init__(self) -> None:
        self.widgets = None                        # the facade (bind)
        self.notebooks: Dict[str, Gtk.Notebook] = {side: self._make_notebook(side) for side in SIDES}
        self.zones: Dict[str, DropZone] = {side: DropZone(side, self) for side in SIDES}
        self.paneds: Dict[str, Gtk.Paned] = {}     # the divider of each side, set by the frame
        self._pages: Dict[str, Gtk.Widget] = {}
        self._titles: Dict[str, str] = {}
        self._names: Dict[Gtk.Widget, str] = {}
        self._windows: List[Tuple[Gtk.Window, Gtk.Notebook]] = []
        self._rendering = 0
        self._dragging = False
        self._reading = False
        self.after_render: Optional[Callable[[Layout], None]] = None   # the frame keeps its menu in step
        self.actions: Optional[Gio.ActionGroup] = None                 # the actions of the tab menu (the frame's "win" group)
        self.registry: Optional[Windows] = None                        # the windows facade (the frame sets it): its tool windows

    # ------------------------------------------------------------------------------------------ the notebooks

    def _make_notebook(self, side: str) -> Gtk.Notebook:
        notebook = Gtk.Notebook()
        notebook.set_scrollable(True)  # tabs scroll: the panel does not grow with its tab labels
        notebook.set_group_name(TOOL_GROUP)
        notebook.set_visible(False)    # a side with no widget shown is closed
        notebook.connect("create-window", self._create_window)
        notebook.connect("page-added", self._page_added, side)
        notebook.connect("page-reordered", self._page_reordered, side)
        notebook.connect("switch-page", self._page_switched)
        # the tab bar takes a tab by itself; a tab dropped on the page below it goes to the end of the side
        body = Gtk.DropTarget.new(Gtk.NotebookPage, Gdk.DragAction.MOVE)
        body.connect("drop", self._zone_dropped, side)
        notebook.add_controller(body)
        if side == "right":
            notebook.set_size_request(RIGHT_WIDTH, -1)
        elif side == "bottom":
            notebook.set_size_request(-1, 160)
        return notebook

    def bind(self, widgets) -> None:
        """The facade the shell reports to."""
        self.widgets = widgets

    def add(self, name: str, title: str, page: Gtk.Widget) -> None:
        """A widget has a page: the shell knows it by name from now on (the facade decides whether and where it is shown)."""
        self._pages[name] = page
        self._titles[name] = title
        self._names[page] = name

    def name_of(self, page: Gtk.Widget) -> Optional[str]:
        return self._names.get(page)

    def page_of(self, name: str) -> Optional[Gtk.Widget]:
        return self._pages.get(name)

    def container_of(self, name: str) -> Optional[Gtk.Notebook]:
        """The notebook that holds the widget now (a side or a window), None while it is hidden."""
        page = self._pages.get(name)
        if page is None:
            return None
        notebook = page.get_ancestor(Gtk.Notebook)
        return notebook if notebook is not None and notebook.page_num(page) >= 0 else None

    def is_on_top(self, name: str) -> bool:
        """Whether the widget is the tab that is shown now (its side is open, or its window holds it)."""
        notebook = self.container_of(name)
        return (notebook is not None and notebook.get_visible()
                and notebook.get_nth_page(notebook.get_current_page()) is self._pages[name])

    # -------------------------------------------------------------------------------------------------- render

    def render(self, layout: Layout) -> None:
        self._rendering += 1
        try:
            for side in SIDES:
                self._fill(side, layout)
            self._follow_windows(layout)
            self._open_sides(layout)
        finally:
            self._rendering -= 1
        self._sync_zones(layout)
        if self.after_render is not None:
            self.after_render(layout)

    def _fill(self, side: str, layout: Layout) -> None:
        notebook = self.notebooks[side]
        wanted = [name for name in layout.shown_on(side) if name in self._pages]
        for index in reversed(range(notebook.get_n_pages())):  # what does not belong here leaves
            child = notebook.get_nth_page(index)
            name = self._names.get(child)
            if name is not None and name not in wanted:
                notebook.detach_tab(child)
        for index, name in enumerate(wanted):                   # what belongs here, in the order of the layout
            child = self._pages[name]
            at = notebook.page_num(child)
            if at == index:
                self._mark(notebook, child, name, layout)
                continue
            if at >= 0:
                notebook.reorder_child(child, index)
            else:
                self._take_out(child)
                notebook.insert_page(child, self._tab_label(name), index)
            self._mark(notebook, child, name, layout)
        top = layout.top_of(side)
        if top in self._pages and notebook.page_num(self._pages[top]) >= 0:
            notebook.set_current_page(notebook.page_num(self._pages[top]))

    def _take_out(self, child: Gtk.Widget) -> None:
        """The page leaves the notebook that holds it, for another one."""
        holder = child.get_ancestor(Gtk.Notebook)
        if holder is not None and holder.page_num(child) >= 0:
            holder.detach_tab(child)

    def _mark(self, notebook: Gtk.Notebook, child: Gtk.Widget, name: str, layout: Optional[Layout] = None) -> None:
        """A tab can be reordered, and dragged away unless the widget is pinned to its side."""
        layout = layout or (self.widgets.layout if self.widgets is not None else None)
        movable = layout is None or layout.can_move(name)
        notebook.set_tab_reorderable(child, True)
        notebook.set_tab_detachable(child, movable)

    def _open_sides(self, layout: Layout) -> None:
        for side in SIDES:
            notebook = self.notebooks[side]
            opened = layout.side_is_open(side)
            if notebook.get_visible() != opened:
                notebook.set_visible(opened)

    # ----------------------------------------------------------------------------------------------- tab labels

    def _tab_label(self, name: str) -> Gtk.Widget:
        label = Gtk.Label(label=self._titles[name])
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", self._tab_menu, name, label)
        label.add_controller(click)
        return label

    def _tab_menu(self, _gesture, _n_press, _x, _y, name: str, label: Gtk.Label) -> None:
        """The right-click menu of a tab: hide it, move it to another side or into a window."""
        if self.widgets is None:
            return
        layout = self.widgets.layout
        model = Gio.Menu()
        hide = Gio.Menu()
        item = Gio.MenuItem.new("Hide", None)
        item.set_action_and_target_value("win.tool-hide", GLib.Variant.new_string(name))
        hide.append_item(item)
        model.append_section(None, hide)
        if layout.can_move(name):
            moves = Gio.Menu()
            for side in SIDES + (WINDOW,):
                if side == layout.side_of(name):
                    continue
                title = "Open in a Window" if side == WINDOW else f"Move to the {SIDE_TITLES[side]} Panel"
                item = Gio.MenuItem.new(title, None)
                item.set_action_and_target_value("win.tool-move", GLib.Variant.new_string(f"{name}|{side}"))
                moves.append_item(item)
            model.append_section(None, moves)
        notebook = label.get_ancestor(Gtk.Notebook)
        if notebook is None:
            return
        # the menu belongs to the notebook and points at the tab (a popover on the small label is measured too small)
        popover = Gtk.PopoverMenu.new_from_model(model)
        popover.set_parent(notebook)
        popover.set_has_arrow(False)
        found, bounds = label.compute_bounds(notebook)
        if found:
            area = Gdk.Rectangle()
            area.x, area.y = int(bounds.get_x()), int(bounds.get_y())
            area.width, area.height = int(bounds.get_width()), int(bounds.get_height())
            popover.set_pointing_to(area)
        popover.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
        popover.popup()

    # ---------------------------------------------------------------------------- what the user does with tabs

    def _side_of_notebook(self, notebook: Gtk.Notebook) -> str:
        for side, known in self.notebooks.items():
            if known is notebook:
                return side
        return WINDOW

    def _page_added(self, notebook: Gtk.Notebook, child: Gtk.Widget, index: int, side: str) -> None:
        name = self._names.get(child)
        if name is None or self._rendering:
            return
        # a tab the user dropped here (GTK put it in the notebook): the layout follows
        self._mark(notebook, child, name)
        self._observed(name, side, index, notebook)

    def _page_reordered(self, notebook: Gtk.Notebook, child: Gtk.Widget, index: int, side: str) -> None:
        name = self._names.get(child)
        if name is None or self._rendering:
            return
        self._observed(name, side, index, notebook)

    def _observed(self, name: str, side: str, index: int, notebook: Gtk.Notebook) -> None:
        if self.widgets is None:
            return
        # the tab bar counts the tabs it shows: the index is a place among the shown widgets
        self.widgets.observe(name, side, index, among_shown=True)
        notebook.set_current_page(notebook.page_num(self._pages[name]))  # the tab that was dropped is the one shown

    def _page_switched(self, notebook: Gtk.Notebook, child: Gtk.Widget, _index: int) -> None:
        name = self._names.get(child)
        if name is not None and not self._rendering and self.widgets is not None:
            self.widgets.observe_select(name)

    # --------------------------------------------------------------------------------------------- windows

    def _create_window(self, _notebook: Gtk.Notebook, _page: Gtk.Widget) -> Gtk.Notebook:
        """A tab dragged out of the frame: a window of its own holds a notebook of the same group, which takes the tab."""
        return self._new_window()[1]

    def _new_window(self) -> Tuple[Gtk.Window, Gtk.Notebook]:
        holder = Gtk.Notebook()
        holder.set_scrollable(True)
        holder.set_group_name(TOOL_GROUP)
        window = Gtk.Window(title="ogmkdev tools", default_width=TOOL_WINDOW.width, default_height=TOOL_WINDOW.height)
        self._adopt(window)  # before the window answers a close of its own: the facade reads its size first
        window.add_css_class("ogmkdev-frame")
        window.set_child(holder)
        if self.actions is not None:
            window.insert_action_group("win", self.actions)  # the tab menu of this window runs the frame's actions
        holder.connect("create-window", self._create_window)
        holder.connect("page-added", self._holder_page_added, window)
        holder.connect("page-removed", self._holder_page_removed, window)
        holder.connect("page-reordered", self._page_reordered, WINDOW)
        holder.connect("switch-page", self._page_switched)
        window.connect("close-request", self._window_closing, holder)
        self._windows.append((window, holder))
        return window, holder

    def _adopt(self, window: Gtk.Window) -> None:
        """A window of tools is a ``tool`` window of the windows facade, named ``tools-1``, ``tools-2`` ... in the order they are open: it
        comes up at the size the window of that name had the last time, and the size it has when it closes is kept."""
        if self.registry is None:
            return
        number = 1
        while self.registry.is_open(f"tools-{number}"):
            number += 1
        name = f"tools-{number}"
        tools = Window(name, window.get_title() or "ogmkdev tools", "tool", default=TOOL_WINDOW)
        if isinstance(self.registry.adopt(tools, window), Failure):
            return
        kept = self.registry.geometry(name)
        if kept is not None:
            window.set_default_size(kept.width, kept.height)
            if kept.maximized:
                window.maximize()

    def _holder_page_added(self, holder: Gtk.Notebook, child: Gtk.Widget, index: int, window: Gtk.Window) -> None:
        name = self._names.get(child)
        if name is not None:
            self._mark(holder, child, name)
            window.set_title(self._window_title(holder, name))
        if name is not None and not self._rendering:
            self._observed(name, WINDOW, index, holder)
        window.present()  # shown with its tab, not as an empty window

    def _holder_page_removed(self, holder: Gtk.Notebook, _child: Gtk.Widget, _index: int, window: Gtk.Window) -> None:
        if holder.get_n_pages() == 0:
            GLib.idle_add(self._close_empty, window)  # the last tab went back to the frame: no empty window stays

    def _window_title(self, holder: Gtk.Notebook, last: str) -> str:
        titles = [self._titles.get(self._names.get(holder.get_nth_page(i), ""), "") for i in range(holder.get_n_pages())]
        return ", ".join(title for title in titles if title) or self._titles.get(last, "ogmkdev tools")

    def _close_empty(self, window: Gtk.Window) -> bool:
        for known, holder in list(self._windows):
            if known is window and holder.get_n_pages() == 0:
                self._windows.remove((known, holder))
                window.destroy()
        return False

    def _window_closing(self, window: Gtk.Window, holder: Gtk.Notebook) -> bool:
        """Closing a tool window gives its tabs back to the sides they came from: no tool is lost with its window."""
        self.give_back(holder)
        self._windows = [(known, held) for known, held in self._windows if known is not window]
        return False  # the window closes

    def give_back(self, holder: Gtk.Notebook) -> None:
        """Every tab of a window goes back to the side it came from, to its place there."""
        names = [self._names[holder.get_nth_page(i)] for i in range(holder.get_n_pages())
                 if holder.get_nth_page(i) in self._names]
        for name in names:
            self.widgets.back(name)

    def close_windows(self) -> None:
        """The tool windows give their tabs back and close (the frame closes, or the panels are restored)."""
        for window, holder in list(self._windows):
            self.give_back(holder)
            window.destroy()
        self._windows = []

    def windows(self) -> List[Gtk.Window]:
        return [window for window, _holder in self._windows]

    def _follow_windows(self, layout: Layout) -> None:
        """A widget the layout puts in a window (from the program) gets a window; a window that holds nothing goes."""
        for name in layout.on(WINDOW):
            page = self._pages.get(name)
            if page is None or not layout.is_shown(name):
                continue
            holder = page.get_ancestor(Gtk.Notebook)
            if holder is not None and holder.page_num(page) >= 0 and any(holder is known for _w, known in self._windows):
                continue
            window, holder = self._new_window()
            self._take_out(page)
            holder.append_page(page, self._tab_label(name))
            self._mark(holder, page, name, layout)
        for window, holder in list(self._windows):
            wanted = [name for name in layout.on(WINDOW) if layout.is_shown(name)]
            for index in reversed(range(holder.get_n_pages())):  # a widget that is hidden or on a side leaves its window
                child = holder.get_nth_page(index)
                name = self._names.get(child)
                if name is not None and name not in wanted:
                    holder.detach_tab(child)
            if holder.get_n_pages() == 0:
                self._windows.remove((window, holder))
                window.destroy()

    def reveal(self, name: str) -> None:
        """A widget in a window of its own comes to the front of it."""
        holder = self.container_of(name)
        if holder is not None and not any(holder is known for known in self.notebooks.values()):
            holder.set_current_page(holder.page_num(self._pages[name]))
            window = holder.get_ancestor(Gtk.Window)
            if window is not None:
                window.present()

    # ------------------------------------------------------------------------------------------- drop zones

    def watch_drags(self, widget: Gtk.Widget) -> None:
        """The drop zones show while a tab of a tool is dragged over ``widget`` (the content of the frame)."""
        motion = Gtk.DropControllerMotion()
        motion.connect("enter", self._drag_entered, widget)
        widget.add_controller(motion)

    def _drag_entered(self, controller: Gtk.DropControllerMotion, x: float, y: float, widget: Gtk.Widget) -> None:
        drop = controller.get_drop()
        drag = drop.get_drag() if drop is not None else None
        if drag is None or self._dragging or self._reading:
            return  # not a drag of this program, or the strips show already
        if not drop.get_formats().contain_gtype(Gtk.NotebookPage):
            return  # not a tab
        # which tab it is: a drag of this program carries the page itself, so it can be read at once
        self._reading = True
        drop.read_value_async(Gtk.NotebookPage, GLib.PRIORITY_DEFAULT, None, self._drag_read, drag)

    def _drag_read(self, drop: Gdk.Drop, result, drag: Gdk.Drag) -> None:
        self._reading = False
        try:
            page = drop.read_value_finish(result)
        except GLib.Error:
            return
        child = page.get_child() if page is not None else None
        if self._names.get(child) is None:
            return  # a tab of the editors, not of a tool
        self._dragging = True
        drag.connect("dnd-finished", self._drag_ended)
        drag.connect("cancel", lambda *_: self._drag_ended())
        self._sync_zones(self.widgets.layout if self.widgets is not None else None)

    def _drag_ended(self, *_args) -> None:
        if not self._dragging:
            return
        self._dragging = False
        for zone in self.zones.values():
            zone.set_visible(False)
            zone._over(False)

    def _sync_zones(self, layout: Optional[Layout]) -> None:
        """While a tab is dragged, every side that cannot take the tab on its own tab bar shows its strip."""
        for side, zone in self.zones.items():
            zone.set_visible(self._dragging and layout is not None and not layout.side_is_open(side))

    def _zone_dropped(self, _target: Gtk.DropTarget, value, _x: float, _y: float, side: str) -> bool:
        child = value.get_child() if value is not None and hasattr(value, "get_child") else None
        name = self._names.get(child)
        self._drag_ended()
        if name is None or self.widgets is None:
            return False
        placed = self.widgets.place(name, side)
        return not isinstance(placed, Failure)
