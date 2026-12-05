"""The windows facade: the windows of the application, real ones behind the registry of ``ogmkdev.kit.windows``.

The registry knows which windows are open and where each one is; the toolkit (``Toolkit``, GTK in the frame) makes and shows
the real windows. ``open`` asks the registry first (a name that is open is refused), has the toolkit create the window at
the remembered geometry, and keeps its handle. When the user closes a window the toolkit says so (``closed``), and the
geometry is remembered for the next time it opens. The geometries are kept between sessions in the global storage.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol, Union

from ..kit import Failure, failed
from ..kit.windows import Geometry, Window, Windows as Registry
from .storage import Storage


class Toolkit(Protocol):
    """What makes the real windows."""

    def create(self, window: Window, geometry: Geometry) -> Any: ...

    def present(self, handle: Any) -> None: ...

    def destroy(self, handle: Any) -> None: ...

    def geometry(self, handle: Any) -> Optional[Geometry]: ...


class Windows:
    def __init__(self, toolkit: Optional[Toolkit] = None, registry: Optional[Registry] = None,
                 storage: Optional[Storage] = None) -> None:
        self.toolkit = toolkit
        self.registry = registry or Registry()
        self.storage = storage
        self._handles: Dict[str, Any] = {}

    def adopt(self, window: Window, handle: Any = None) -> Union[Window, Failure]:
        """A window that exists already (the main window of the frame, a dialog the application made) is taken in."""
        opened = self.registry.open(window)
        if not isinstance(opened, Failure):
            self._handles[window.name] = handle
        return opened

    def open(self, window: Window, geometry: Optional[Geometry] = None) -> Union[Any, Failure]:
        """Opens a window through the toolkit and returns its handle; a name that is open or a kind that does not exist is
        refused. The window comes up where it was the last time, unless a geometry is given."""
        if self.toolkit is None:
            return failed("there is no toolkit")
        opened = self.registry.open(window, geometry)
        if isinstance(opened, Failure):
            return opened
        handle = self.toolkit.create(window, self.registry.geometry(window.name) or window.default)
        self._handles[window.name] = handle
        return handle

    def close(self, name: str) -> bool:
        """The program closes a window: its geometry is remembered first, then the toolkit destroys it."""
        if not self.registry.is_open(name):
            return False
        handle = self._handles.get(name)
        self.remember(name)
        if self.toolkit is not None and handle is not None:
            self.toolkit.destroy(handle)
        return self.closed(name)

    def closed(self, name: str) -> bool:
        """The toolkit reports that a window is closed (the user did it): the registry forgets it."""
        self._handles.pop(name, None)
        return self.registry.close(name)

    def remember(self, name: str) -> None:
        """Reads where the window is now and keeps it for the next time it opens."""
        handle = self._handles.get(name)
        if self.toolkit is None or handle is None:
            return
        geometry = self.toolkit.geometry(handle)
        if geometry is not None:
            self.registry.set_geometry(name, geometry)

    def present(self, name: str) -> bool:
        handle = self._handles.get(name)
        if self.toolkit is None or handle is None:
            return False
        self.toolkit.present(handle)
        return True

    def handle(self, name: str) -> Any:
        return self._handles.get(name)

    def is_open(self, name: str) -> bool:
        return self.registry.is_open(name)

    def names(self, kind: Optional[str] = None) -> List[str]:
        return self.registry.names(kind)

    def modal(self) -> Optional[str]:
        """The window that holds the input, if a modal one is open."""
        return self.registry.modal()

    # ------------------------------------------------------------------------------------------- persistence

    def save(self) -> Union[str, Failure]:
        if self.storage is None:
            return failed("there is no storage")
        for name in self.registry.names():
            self.remember(name)
        space = self.storage.namespace("ui", "global")
        return space if isinstance(space, Failure) else space.set("windows", self.registry.snapshot())

    def load(self) -> Union[None, Failure]:
        if self.storage is None:
            return failed("there is no storage")
        space = self.storage.namespace("ui", "global")
        if isinstance(space, Failure):
            return space
        data = space.get("windows")
        return None if data is None else self.registry.restore(data)

    def describe(self) -> List[str]:
        return self.registry.describe()
