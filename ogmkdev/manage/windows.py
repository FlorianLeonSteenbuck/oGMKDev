"""The windows facade: the windows of the application, real ones behind the registry of ``ogmkdev.kit.windows``.

The registry knows which windows are open and where each one is; the toolkit (``Toolkit``, GTK in the frame) makes and shows
the real windows. ``open`` asks the registry first (a name that is open is refused), has the toolkit create the window at
the remembered geometry, and keeps its handle. A window can go in ways nobody reports (the program destroys it, a toolkit
says "destroyed" late or not at all), so what is asked of the facade is checked against the toolkit first: a window the toolkit
does not have any more (``alive``) is closed before the answer is given. The toolkit is also asked to ``watch`` every window that is
made or adopted: when the user asks to close one, it says so while the window still has its size, and the geometry is remembered
for the next time the window opens. The geometries are kept between sessions in the global storage.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Protocol, Set, Union

from ..kit import Failure, failed
from ..kit.windows import Geometry, Window, Windows as Registry
from .storage import Storage


# the kinds of windows that come back where they were: a dialog opens over its window, and a popup next to the pointer
PLACED_KINDS = ("main", "tool")


class Toolkit(Protocol):
    """What makes the real windows."""

    def create(self, window: Window, geometry: Geometry) -> Any: ...

    def present(self, handle: Any) -> None: ...

    def destroy(self, handle: Any) -> None: ...

    def geometry(self, handle: Any) -> Optional[Geometry]: ...

    def alive(self, handle: Any) -> bool:
        """Whether the window is still there (it is not once it is closed or destroyed, by whom ever)."""

    def watch(self, handle: Any, closing: Callable[[], None]) -> None:
        """``closing`` is to be called when the user asks to close the window, while it still has its place and size."""


class Windows:
    def __init__(self, toolkit: Optional[Toolkit] = None, registry: Optional[Registry] = None,
                 storage: Optional[Storage] = None) -> None:
        self.toolkit = toolkit
        self.registry = registry or Registry()
        self.storage = storage
        self._handles: Dict[str, Any] = {}
        self._placed: Set[str] = set()  # the names of main and tool windows whose place was read (or kept from the last session)

    def adopt(self, window: Window, handle: Any = None) -> Union[Window, Failure]:
        """A window that exists already (the main window of the frame, a dialog the application made) is taken in."""
        opened = self.registry.open(window)
        if not isinstance(opened, Failure):
            self.attach(window.name, handle)
        return opened

    def attach(self, name: str, handle: Any) -> bool:
        """The real window of a name that is open is known: it is kept, and watched as every window is. A dialog that the application
        opens takes its name first and is made after that, so it is attached when it exists."""
        if not self.registry.is_open(name):
            return False
        self._handles[name] = handle
        if self.toolkit is not None and handle is not None:
            self.toolkit.watch(handle, self._closing(name, handle))
        return True

    def open(self, window: Window, geometry: Optional[Geometry] = None) -> Union[Any, Failure]:
        """Opens a window through the toolkit and returns its handle; a name that is open or a kind that does not exist is
        refused. The window comes up where it was the last time, unless a geometry is given."""
        if self.toolkit is None:
            return failed("there is no toolkit")
        self._forget_the_gone()
        opened = self.registry.open(window, geometry)
        if isinstance(opened, Failure):
            return opened
        handle = self.toolkit.create(window, self.registry.geometry(window.name) or window.default)
        self._handles[window.name] = handle
        self.toolkit.watch(handle, self._closing(window.name, handle))
        return handle

    def close(self, name: str) -> bool:
        """The program closes a window: its geometry is remembered first, then the toolkit destroys it."""
        if not self.registry.is_open(name):
            return False
        handle = self._handles.get(name)
        self.remember(name)
        if self.toolkit is not None and handle is not None:
            self.toolkit.destroy(handle)
        self.closed(name)
        return True

    def closed(self, name: str) -> bool:
        """The toolkit reports that a window is closed (the user did it): the registry forgets it."""
        self._handles.pop(name, None)
        return self.registry.close(name)

    def _closing(self, name: str, handle: Any) -> Callable[[], None]:
        """What the toolkit calls when the user asks to close the window ``handle`` of ``name``: where the window is now is kept.
        A window of the name that is not the one that is open now (an older one, closing late) is not asked."""
        def closing() -> None:
            if self._handles.get(name) is handle:
                self.remember(name)

        return closing

    def _forget_the_gone(self) -> None:
        """The windows the toolkit does not have any more are closed: a window that went without a word is no open window."""
        if self.toolkit is None:
            return
        for name, handle in list(self._handles.items()):
            if handle is not None and not self.toolkit.alive(handle):
                self.closed(name)

    def remember(self, name: str) -> None:
        """Reads where the window is now and keeps it for the next time it opens."""
        handle = self._handles.get(name)
        if self.toolkit is None or handle is None:
            return
        geometry = self.toolkit.geometry(handle)
        if geometry is not None:
            self.registry.set_geometry(name, geometry)
            window = self.registry.get(name)
            if window is not None and window.kind in PLACED_KINDS:
                self._placed.add(name)

    def present(self, name: str) -> bool:
        handle = self._handles.get(name)
        if self.toolkit is None or handle is None:
            return False
        self.toolkit.present(handle)
        return True

    def handle(self, name: str) -> Any:
        return self._handles.get(name)

    def geometry(self, name: str) -> Optional[Geometry]:
        """Where the window of a name is, as it was last read, or was the last time when it is not open (None: it never was)."""
        return self.registry.geometry(name)

    def is_open(self, name: str) -> bool:
        self._forget_the_gone()
        return self.registry.is_open(name)

    def names(self, kind: Optional[str] = None) -> List[str]:
        self._forget_the_gone()
        return self.registry.names(kind)

    def modal(self) -> Optional[str]:
        """The window that holds the input, if a modal one is open."""
        self._forget_the_gone()
        return self.registry.modal()

    # ------------------------------------------------------------------------------------------- persistence

    def save(self) -> Union[str, Failure]:
        if self.storage is None:
            return failed("there is no storage")
        self._forget_the_gone()
        for name in self.registry.names():
            self.remember(name)
        space = self.storage.namespace("ui", "global")
        if isinstance(space, Failure):
            return space
        kept = self.registry.snapshot()
        # a question or a dialog has no place of its own that is worth keeping: only the windows that were placed are
        kept["geometry"] = {name: place for name, place in kept["geometry"].items() if name in self._placed}
        return space.set("windows", kept)

    def load(self) -> Union[None, Failure]:
        if self.storage is None:
            return failed("there is no storage")
        space = self.storage.namespace("ui", "global")
        if isinstance(space, Failure):
            return space
        data = space.get("windows")
        if data is None:
            return None
        restored = self.registry.restore(data)
        if restored is None:
            self._placed.update(name for name in data["geometry"] if self.registry.geometry(name) is not None)
        return restored

    def describe(self) -> List[str]:
        self._forget_the_gone()
        return self.registry.describe()
