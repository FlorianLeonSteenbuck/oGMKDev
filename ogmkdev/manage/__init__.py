"""The managers: the facades that hold the kits together in the application, and the service manager.

``ogmkdev.kit`` has the APIs (widgets, windows, dialogs, storage, settings, menus, interact, channels), each one standing on
its own. This package has what joins them into one application, and nothing else: one facade for each

=============  ==============================================================================================
``widgets``    the tool widgets: the layout of the kit and the toolkit that shows it
``windows``    the windows: the registry of the kit and the toolkit that makes them
``dialogs``    the questions and the dialog windows, tracked as windows
``storage``    the documents of the kit, and the projects file
``settings``   the options of the kit, over the EditorConfig files
``services``   the service manager: ctl-style control and channels, no listeners
=============  ==============================================================================================

``Manage`` holds them, and the kits that every part shares (the menu bar and the context menus, and the surface that
hover and clicks ask). The frame makes one ``Manage``; an extension is given it and adds to it.
"""

from __future__ import annotations

from typing import Any, List, Optional

from ..kit.interact import Surface
from ..kit.menus import Contexts, MenuBar
from .dialogs import Dialogs
from .services import Services
from .settings import Settings
from .storage import Storage
from .widgets import Widgets
from .windows import Windows


class Manage:
    """The application's facades in one place, and the shared kits."""

    def __init__(self, project_folder: str, *, config_folder: Optional[str] = None, global_settings: Optional[str] = None,
                 shell: Any = None, toolkit: Any = None, backend: Any = None) -> None:
        self.storage = Storage(project_folder, config_folder)
        self.settings = Settings(project_folder, global_settings)
        self.windows = Windows(toolkit, storage=self.storage)
        self.dialogs = Dialogs(backend, self.windows)
        self.widgets = Widgets(shell=shell, storage=self.storage)
        self.services = Services()
        # kits every part shares: they are not facades, but one instance of each belongs to the application
        self.menus = MenuBar()
        self.contexts = Contexts()
        self.surface = Surface()

    def use_project(self, folder: str) -> None:
        """The project changed: what is kept per project follows."""
        self.storage.use_project(folder)
        self.settings.use_project(folder)

    def close(self) -> None:
        """The application ends: the services stop, and the layout and the window places are kept."""
        self.services.stop_all()
        self.widgets.save()
        self.windows.save()

    def overview(self) -> str:
        """Everything the application is made of now, as text for a developer: the layout, the windows, the services, the
        storage, the settings, the menus and the things that hover and clicks ask."""
        sections = [
            ("Widgets", self.widgets.describe()),
            ("Windows", self.windows.describe()),
            ("Services", self.services.describe()),
            ("Storage", self.storage.describe()),
            ("Settings", self.settings.describe()),
            ("Menus", [f"{len(self.menus.titles())} menu(s), {len(self.menus.actions())} action(s): "
                       f"{', '.join(self.menus.titles())}",
                       f"context menus: {', '.join(self.contexts.names()) or 'none'}"]),
            ("Hover and clicks", [f"providers: {', '.join(self.surface.names()) or 'none'}"]),
        ]
        lines: List[str] = []
        for title, rows in sections:
            lines.append(title)
            lines += [f"  {row}" for row in (rows or ["none"])]
        return "\n".join(lines)
