"""Windows: which windows exist, what kind they are, and where and how big.

A window is described by its ``Window`` (name, title, kind) and its ``Geometry``. This kit keeps the list of the windows
that are open and remembers the geometry of every window by name, also after it closed, so a tool window comes back where it
was. It knows nothing of GTK: ``ogmkdev.manage.windows`` creates the real windows.

Kinds: ``main`` (the frame), ``tool`` (a tool widget torn out of the frame), ``dialog`` (a window that asks something)
and ``popup`` (a small window next to the pointer, such as a toast).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Tuple, Union

from . import Failure, failed

KINDS = ("main", "tool", "dialog", "popup")


@dataclass(frozen=True)
class Geometry:
    x: int = -1                # -1: the window system decides
    y: int = -1
    width: int = 800
    height: int = 600
    maximized: bool = False

    def as_list(self) -> list:
        return [self.x, self.y, self.width, self.height, self.maximized]

    @staticmethod
    def from_list(data: Any) -> Union["Geometry", Failure]:
        if (not isinstance(data, (list, tuple)) or len(data) != 5
                or not all(isinstance(number, int) and not isinstance(number, bool) for number in data[:4])
                or not isinstance(data[4], bool)):
            return failed("expected [x, y, width, height, maximized]")
        if data[2] < 1 or data[3] < 1:
            return failed("a window has a size")
        return Geometry(*data)


@dataclass(frozen=True)
class Window:
    name: str
    title: str = ""
    kind: str = "tool"
    modal: bool = False
    default: Geometry = Geometry()


class Windows:
    """The windows that are open, in the order they opened, and the geometry remembered for every name."""

    def __init__(self) -> None:
        self._open: Dict[str, Window] = {}
        self._geometry: Dict[str, Geometry] = {}

    def open(self, window: Window, geometry: Optional[Geometry] = None) -> Union[Window, Failure]:
        """A window opens. Its geometry is the one given, else the one remembered for the name, else its default. A name
        that is open already, a kind that does not exist, or a second main window is refused."""
        if window.name in self._open:
            return failed(f"the window {window.name!r} is open already")
        if window.kind not in KINDS:
            return failed(f"kind is one of {KINDS}, not {window.kind!r}")
        if window.kind == "main" and self.main() is not None:
            return failed("there is a main window already")
        self._open[window.name] = window
        self._geometry[window.name] = geometry or self._geometry.get(window.name) or window.default
        return window

    def close(self, name: str) -> bool:
        """A window closes; its geometry stays remembered. Whether it was open."""
        return self._open.pop(name, None) is not None

    def get(self, name: str) -> Optional[Window]:
        return self._open.get(name)

    def is_open(self, name: str) -> bool:
        return name in self._open

    def names(self, kind: Optional[str] = None) -> List[str]:
        return [name for name, window in self._open.items() if kind is None or window.kind == kind]

    def main(self) -> Optional[str]:
        found = self.names("main")
        return found[0] if found else None

    def modal(self) -> Optional[str]:
        """The window that holds the input: the last modal window that opened."""
        modal = [name for name, window in self._open.items() if window.modal]
        return modal[-1] if modal else None

    def geometry(self, name: str) -> Optional[Geometry]:
        return self._geometry.get(name)

    def set_geometry(self, name: str, geometry: Geometry) -> None:
        """The window moved or changed its size (or it is a closed window whose place is set ahead)."""
        self._geometry[name] = geometry

    def resize(self, name: str, width: int, height: int) -> bool:
        current = self._geometry.get(name)
        if current is None or width < 1 or height < 1:
            return False
        self._geometry[name] = replace(current, width=width, height=height)
        return True

    # ------------------------------------------------------------------------------------------ the state

    def snapshot(self) -> Dict[str, Any]:
        """The geometries as plain data; the open windows are not kept, only where each name was."""
        return {"geometry": {name: geometry.as_list() for name, geometry in self._geometry.items()}}

    def restore(self, data: Any) -> Union[None, Failure]:
        if not isinstance(data, dict) or not isinstance(data.get("geometry"), dict):
            return failed("expected an object with geometry")
        for name, entry in data["geometry"].items():
            geometry = Geometry.from_list(entry)
            if not isinstance(geometry, Failure):
                self._geometry[name] = geometry
        return None

    def describe(self) -> List[str]:
        lines = []
        for name, window in self._open.items():
            geometry = self._geometry[name]
            lines.append(f"{name:<14} {window.kind:<6} {geometry.width}x{geometry.height}"
                         f"{' modal' if window.modal else ''}{' maximized' if geometry.maximized else ''}")
        return lines
