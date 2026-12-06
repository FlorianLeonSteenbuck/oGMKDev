"""The icons of the frame: one icon theme of our own, ``ogmkdev/icons/ogmkdev``, instead of whatever theme the system has.

The icons are flat symbolic SVGs. GTK paints a symbolic icon in the colour of the widget it is in (the CSS ``color``), so the same
file is dark on the light palette and light on the dark one, and the toolbar gives a button the colour of its role
(``ogmkdev/frame/theme.py``, ``tone_css``). The theme draws the icons of the frame and also the ones GTK asks for in its own
widgets (the arrow of a submenu, the arrows of the tabs and of the tree, the check marks, the magnifier of a search field), so a
menu looks the same on every system. Only icons that neither the frame nor GTK's widgets in it use are left to the theme it
inherits from (Adwaita, then hicolor, then GTK's built-in ones).

The files are drawn by ``tools/make_icons.py`` (see there). To add an icon: add it to that script, run the script, and use its
name; the test of the icons fails for a name the code uses that the theme does not draw.
"""

from __future__ import annotations

import os
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk  # noqa: E402

THEME = "ogmkdev"
SEARCH_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")  # the folder that holds the theme
THEME_FOLDER = os.path.join(SEARCH_PATH, THEME)
# The logo of the program. A package installs it under the name of the program in the hicolor theme; a checkout has it here only.
APP_ICON = "ogmkdev"
LOGO_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "packaging", "logo.svg")

# The icons of the tree. The name is also the kind of the row (the tree keeps the name in a column), so a folder is told by it.
FOLDER = "folder-symbolic"
FILE = "text-x-generic-symbolic"
LOOSE = "ogmkdev-loose-symbolic"
# The icons of the Staging tool, which shows what runs on a machine (no folders): the machine, a pod, a container.
MACHINE = "ogmkdev-machine-symbolic"
POD = "ogmkdev-pod-symbolic"
CONTAINER = "ogmkdev-container-symbolic"

# The icons GTK asks for in its own widgets: the arrows of menus, tabs, dropdowns and the tree (pan-*, go-*), the check mark of a
# menu, the menu button, the spinner, the window buttons, the magnifier and the clear button of a search field, the buttons of a
# spin button. The theme draws them all.
GTK_NAMES = (
    "pan-down-symbolic", "pan-up-symbolic", "pan-start-symbolic", "pan-end-symbolic",
    "pan-start-symbolic-rtl", "pan-end-symbolic-rtl", "go-next-symbolic", "go-previous-symbolic",
    "go-up-symbolic", "go-down-symbolic", "object-select-symbolic", "open-menu-symbolic", "view-more-symbolic",
    "process-working-symbolic", "system-run-symbolic", "edit-find-symbolic", "system-search-symbolic",
    "edit-clear-symbolic", "list-add-symbolic", "list-remove-symbolic", "value-increase-symbolic",
    "value-decrease-symbolic", "window-close-symbolic", "window-minimize-symbolic", "window-maximize-symbolic",
    "window-restore-symbolic",
)


def install(display) -> None:
    """Makes the theme known to GTK and selects it for ``display``: the frame draws its icons from it and from nothing else."""
    icons = Gtk.IconTheme.get_for_display(display)
    if SEARCH_PATH not in (icons.get_search_path() or []):
        icons.add_search_path(SEARCH_PATH)
    Gtk.Settings.get_for_display(display).set_property("gtk-icon-theme-name", THEME)


def logo_for(display, size: int = 128):
    """What the About dialog shows as the logo: ``("name", APP_ICON)`` when the icon theme has the logo (the program is installed),
    else ``("paintable", ...)`` made of ``packaging/logo.svg`` (the program runs from a checkout: GTK would draw its "image
    missing" picture for the name), else ``None``."""
    if Gtk.IconTheme.get_for_display(display).has_icon(APP_ICON):
        return "name", APP_ICON
    if os.path.isfile(LOGO_FILE):
        return "paintable", Gtk.IconPaintable.new_for_file(Gio.File.new_for_path(LOGO_FILE), size, 1)
    return None


def file_of(name: str) -> Optional[str]:
    """The file the theme has for an icon name, None when the theme does not draw it."""
    for context in ("actions", "places", "mimetypes"):
        path = os.path.join(THEME_FOLDER, "scalable", context, name + ".svg")
        if os.path.isfile(path):
            return path
    return None
