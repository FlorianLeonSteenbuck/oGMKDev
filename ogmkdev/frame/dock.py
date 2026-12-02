"""Moving the tool panels of the frame. A tab of the left or the bottom panel can be dragged to the other panel, reordered inside
its panel, or dragged out of the frame into a window of its own. The two tool panels share one drag group; the editor panes
keep their own group, so a tool tab does not land among the editors. Closing a tool window gives its tabs back to the left
panel, so no tool is lost with its window.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

TOOL_GROUP = "ogmkdev-tools"


class DockMixin:
    """The tool panels of the frame can be rearranged and torn out into windows."""

    def _make_tools_movable(self, notebook: Gtk.Notebook) -> None:
        notebook.set_group_name(TOOL_GROUP)
        notebook.connect("create-window", self._tool_window_for)
        notebook.connect("page-added", self._tool_tab_added)
        for index in range(notebook.get_n_pages()):
            self._tool_tab_added(notebook, notebook.get_nth_page(index), index)

    def _tool_tab_added(self, notebook: Gtk.Notebook, child: Gtk.Widget, _index=None) -> None:
        notebook.set_tab_reorderable(child, True)
        notebook.set_tab_detachable(child, True)

    def _tool_window_for(self, _notebook: Gtk.Notebook, _page: Gtk.Widget) -> Gtk.Notebook:
        """A tab dragged out of the frame: a window of its own holds a notebook of the same group, which takes the tab."""
        if not hasattr(self, "_tool_windows"):
            self._tool_windows = []
        holder = Gtk.Notebook()
        holder.set_scrollable(True)
        window = Gtk.Window(title="ogmkdev tools", default_width=520, default_height=360)
        window.set_child(holder)
        self._make_tools_movable(holder)
        window.connect("close-request", self._tool_window_closed, holder)
        self._tool_windows.append(window)
        holder.connect("page-added", lambda *_: window.present())  # shown with its tab, not as an empty notebook
        return holder

    def _tool_window_closed(self, window: Gtk.Window, holder: Gtk.Notebook) -> bool:
        self._give_back_tabs(holder)
        if window in getattr(self, "_tool_windows", []):
            self._tool_windows.remove(window)
        return False  # the window closes

    def _give_back_tabs(self, holder: Gtk.Notebook) -> None:
        """Moves every tab of a tool window back into the left panel."""
        while holder.get_n_pages() > 0:
            page = holder.get_nth_page(0)
            title = holder.get_tab_label_text(page) or "Tool"
            holder.remove_page(0)
            self.left.append_page(page, Gtk.Label(label=title))

    def _return_tool_tabs(self) -> None:
        """The frame closes: the tool windows give their tabs back and close."""
        for window in list(getattr(self, "_tool_windows", [])):
            holder = window.get_child()
            if isinstance(holder, Gtk.Notebook):
                self._give_back_tabs(holder)
            window.destroy()
        self._tool_windows = []
