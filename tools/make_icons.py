"""Writes the SVG files of the icon theme of the frame (ogmkdev/icons/ogmkdev).

The icons are symbolic icons: flat shapes that GTK paints in the colour of the widget they are in (the CSS ``color``), so the
same file is dark on the light palette and light on the dark one, and a button of the toolbar gets the colour of its role
(ogmkdev/frame/theme.py). A symbolic icon must be made of filled ``path`` elements (GTK sets the fill of ``path``, ``rect`` and
``circle`` and nothing else): there are no strokes, a line is a thin polygon. This script draws the shapes from points (lines
with a width, outlines of polygons, rings, arcs), so every icon has the same line widths, and writes one file per icon. The
files are committed; run the script from the repository root when an icon changes:

    python3 tools/make_icons.py            # write the files
    python3 tools/make_icons.py --check    # exit status 1 when a file differs from what the script draws

The icons are drawn for 16 px and scale: the SVG has a 16x16 view box and the theme (index.theme) says Scalable.
"""

from __future__ import annotations

import math
import os
import sys
from typing import Callable, Dict, List, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
THEME = os.path.join(ROOT, "ogmkdev", "icons", "ogmkdev")

Point = Tuple[float, float]

LINE = 1.5   # the width of an outline
STROKE = 2.0  # the width of the lines of a glyph (arrows, plus, cross)


# ---------------------------------------------------------------------------------------------------- geometry


def number(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def contour(points: Sequence[Point]) -> str:
    """The path data of a closed polygon."""
    return "M" + "L".join(f"{number(x)} {number(y)}" for x, y in points) + "Z"


def area(points: Sequence[Point]) -> float:
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, list(points[1:]) + [points[0]])) / 2


def unit(dx: float, dy: float) -> Point:
    length = math.hypot(dx, dy)
    return dx / length, dy / length


def inset(points: Sequence[Point], width: float) -> List[Point]:
    """The polygon moved inwards by ``width`` (mitred corners): the inner contour of an outline."""
    count = len(points)
    side = 1 if area(points) > 0 else -1  # the inside is on the left of the edges when the area is positive
    normals = []
    for index in range(count):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % count]
        dx, dy = unit(x2 - x1, y2 - y1)
        normals.append((-dy * side, dx * side))
    moved = []
    for index in range(count):
        (n1x, n1y), (n2x, n2y) = normals[index - 1], normals[index]
        factor = width / (1 + n1x * n2x + n1y * n2y)
        moved.append((points[index][0] + (n1x + n2x) * factor, points[index][1] + (n1y + n2y) * factor))
    return moved


def outline(points: Sequence[Point], width: float = LINE) -> str:
    """The border of a polygon as one path (outer and inner contour, to be filled with the even-odd rule)."""
    return contour(points) + contour(inset(points, width))


def line(points: Sequence[Point], width: float = STROKE) -> str:
    """A line through ``points`` with a width, as a polygon (square ends, mitred joins)."""
    count = len(points)
    directions = [unit(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) for i in range(count - 1)]
    normals = [(-dy, dx) for dx, dy in directions]
    half = width / 2
    left, right = [], []
    for index, (x, y) in enumerate(points):
        if index == 0:
            nx, ny, factor = normals[0][0], normals[0][1], half
        elif index == count - 1:
            nx, ny, factor = normals[-1][0], normals[-1][1], half
        else:
            (n1x, n1y), (n2x, n2y) = normals[index - 1], normals[index]
            factor = half / (1 + n1x * n2x + n1y * n2y)
            nx, ny = n1x + n2x, n1y + n2y
        left.append((x + nx * factor, y + ny * factor))
        right.append((x - nx * factor, y - ny * factor))
    return contour(left + right[::-1])


def arc(cx: float, cy: float, radius: float, start: float, end: float, steps: int = 14) -> List[Point]:
    """Points on a circle, from angle ``start`` to ``end`` in degrees (0 is to the right, 90 is down)."""
    return [(cx + radius * math.cos(math.radians(start + (end - start) * i / steps)),
             cy + radius * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]


def disc(cx: float, cy: float, radius: float) -> str:
    return (f"M{number(cx - radius)} {number(cy)}a{number(radius)} {number(radius)} 0 1 0 {number(2 * radius)} 0"
            f"a{number(radius)} {number(radius)} 0 1 0 {number(-2 * radius)} 0Z")


def ring(cx: float, cy: float, radius: float, width: float = LINE) -> str:
    return disc(cx, cy, radius) + disc(cx, cy, radius - width)


def box(x: float, y: float, width: float, height: float, radius: float = 0) -> str:
    if not radius:
        return contour([(x, y), (x + width, y), (x + width, y + height), (x, y + height)])
    r = number(radius)
    across, down = width - 2 * radius, height - 2 * radius
    return (f"M{number(x + radius)} {number(y)}h{number(across)}a{r} {r} 0 0 1 {r} {r}v{number(down)}"
            f"a{r} {r} 0 0 1 -{r} {r}h{number(-across)}a{r} {r} 0 0 1 -{r} -{r}"
            f"v{number(-down)}a{r} {r} 0 0 1 {r} -{r}Z")


def box_outline(x: float, y: float, width: float, height: float, thickness: float = LINE) -> str:
    return box(x, y, width, height) + box(x + thickness, y + thickness, width - 2 * thickness, height - 2 * thickness)


def triangle(*points: Point) -> str:
    return contour(points)


def flip(points: Sequence[Point]) -> List[Point]:
    """The points mirrored on the vertical middle line of the icon."""
    return [(16 - x, y) for x, y in points]


# ---------------------------------------------------------------------------------------------------- the icons

Icon = List[Tuple[str, str]]  # (path data, fill rule): one <path> each


def shape(data: str, evenodd: bool = False) -> Tuple[str, str]:
    return data, "evenodd" if evenodd else "nonzero"


PAGE = [(3, 1), (9.5, 1), (13, 4.5), (13, 15), (3, 15)]
FOLD = [(9.5, 1.4), (9.5, 4.5), (12.6, 4.5)]
FOLDER = [(1.5, 2.5), (6, 2.5), (7.6, 4.3), (14.5, 4.3), (14.5, 13.5), (1.5, 13.5)]
DISK = [(2, 2), (11.6, 2), (14, 4.4), (14, 14), (2, 14)]
WARNING = [(8, 1.8), (15, 13.8), (1, 13.8)]


def chevron(direction: str, width: float = STROKE) -> Icon:
    """A pan arrow: a chevron that points down, up, left (``start``) or right (``end``)."""
    points = {"down": [(3.5, 6), (8, 10.5), (12.5, 6)], "up": [(3.5, 10), (8, 5.5), (12.5, 10)],
              "end": [(6, 3.5), (10.5, 8), (6, 12.5)], "start": [(10, 3.5), (5.5, 8), (10, 12.5)]}[direction]
    return [shape(line(points, width))]


def arrow(direction: str) -> Icon:
    """go-up and go-down: a shaft with a head."""
    if direction == "up":
        return [shape(line([(8, 14), (8, 4)])), shape(line([(3.5, 8), (8, 3.5), (12.5, 8)]))]
    return [shape(line([(8, 2), (8, 12)])), shape(line([(3.5, 8), (8, 12.5), (12.5, 8)]))]


def undo(mirrored: bool) -> Icon:
    """An arrow that turns back: the head on the left (undo) or on the right (redo)."""
    body = [(5.2, 6.4)] + arc(8.4, 9.9, 3.5, -90, 90, 10)[1:] + [(5.4, 13.4)]
    head = [(1.4, 6.4), (5.6, 2.6), (5.6, 10.2)]
    if mirrored:
        body, head = flip(body), flip(head)
    return [shape(line(body, 1.9)), shape(contour(head))]


def magnifier() -> Icon:
    return [shape(ring(6.5, 6.5, 5.25, 1.8), True), shape(line([(10.2, 10.2), (14.2, 14.2)], 2.3))]


def gear() -> Icon:
    teeth = 8
    points: List[Point] = []
    for tooth in range(teeth):
        centre = 360 / teeth * tooth - 90
        for angle, radius in ((centre - 13, 4.9), (centre - 8, 6.9), (centre + 8, 6.9), (centre + 13, 4.9)):
            points.append((8 + radius * math.cos(math.radians(angle)), 8 + radius * math.sin(math.radians(angle))))
    return [shape(contour(points) + disc(8, 8, 2.4), True)]


def plus(cx: float = 8, cy: float = 8, half: float = 4.5, width: float = STROKE) -> Icon:
    return [shape(line([(cx - half, cy), (cx + half, cy)], width)), shape(line([(cx, cy - half), (cx, cy + half)], width))]


def cross(low: float = 3.6, high: float = 12.4, width: float = STROKE) -> Icon:
    return [shape(line([(low, low), (high, high)], width)), shape(line([(high, low), (low, high)], width))]


ICONS: Dict[str, Dict[str, Callable[[], Icon]]] = {
    # ------------------------------------------------------------------ the toolbar and the menus
    "actions": {
        "document-new-symbolic": lambda: [shape(outline(PAGE), True), shape(line(FOLD, LINE)),
                                          shape(line([(5.4, 9.2), (10.6, 9.2)], LINE)),
                                          shape(line([(8, 6.6), (8, 11.8)], LINE))],
        "document-open-symbolic": lambda: [
            shape(line([(1.9, 13.5), (1.9, 2.5), (6, 2.5), (7.6, 4.3), (13.1, 4.3), (13.1, 6.6)], LINE)),
            shape(outline([(3.4, 6.8), (15, 6.8), (12.7, 13.6), (1.1, 13.6)]), True)],
        "document-save-symbolic": lambda: [
            shape(outline(DISK), True), shape(box(5, 2.4, 5.6, 3.2)),
            shape(line([(4.7, 14), (4.7, 9.4), (11.3, 9.4), (11.3, 14)], LINE))],
        "edit-undo-symbolic": lambda: undo(False),
        "edit-redo-symbolic": lambda: undo(True),
        "edit-find-symbolic": magnifier,
        "system-search-symbolic": magnifier,
        "edit-clear-symbolic": lambda: cross(4, 12, 1.8),
        "ogmkdev-reveal-symbolic": lambda: [
            shape(ring(8, 8, 4.9, LINE), True), shape(disc(8, 8, 1.7)),
            shape(line([(8, 0.8), (8, 3.6)], LINE)), shape(line([(8, 12.4), (8, 15.2)], LINE)),
            shape(line([(0.8, 8), (3.6, 8)], LINE)), shape(line([(12.4, 8), (15.2, 8)], LINE))],
        "media-playback-start-symbolic": lambda: [shape(triangle((5, 2.5), (13.5, 8), (5, 13.5)))],
        "media-playback-stop-symbolic": lambda: [shape(box(3.5, 3.5, 9, 9, 1.2))],
        "system-run-symbolic": gear,
        "ogmkdev-breakpoint-symbolic": lambda: [shape(disc(8, 8, 5.2))],
        "ogmkdev-step-over-symbolic": lambda: [
            shape(line(arc(8, 9.2, 5.2, 180, 360, 12), 1.9)), shape(triangle((11.2, 8.6), (15.8, 8.6), (13.5, 12.4))),
            shape(disc(8, 13.2, 1.6))],
        "ogmkdev-step-into-symbolic": lambda: [
            shape(line([(8, 1.5), (8, 7.4)], STROKE)), shape(triangle((3.8, 6.6), (12.2, 6.6), (8, 11.2))),
            shape(line([(4.4, 14), (11.6, 14)], LINE))],
        "ogmkdev-step-out-symbolic": lambda: [
            shape(line([(8, 6.4), (8, 11.8)], STROKE)), shape(triangle((3.8, 7.4), (12.2, 7.4), (8, 2.4))),
            shape(line([(4.4, 14), (11.6, 14)], LINE))],
        "dialog-warning-symbolic": lambda: [
            shape(outline(WARNING, 1.7), True), shape(line([(8, 5.8), (8, 9.6)], 1.7)), shape(disc(8, 11.5, 1))],
        "list-add-symbolic": plus,
        "value-increase-symbolic": plus,
        "list-remove-symbolic": lambda: [shape(line([(3.5, 8), (12.5, 8)]))],
        "value-decrease-symbolic": lambda: [shape(line([(3.5, 8), (12.5, 8)]))],
        "object-select-symbolic": lambda: [shape(line([(2.8, 8.4), (6.4, 12), (13.2, 4.6)], STROKE))],
        "open-menu-symbolic": lambda: [shape(line([(2, y), (14, y)], 1.8)) for y in (3.6, 8, 12.4)],
        "view-more-symbolic": lambda: [shape(disc(x, 8, 1.6)) for x in (3, 8, 13)],
        "process-working-symbolic": lambda: [shape(line(arc(8, 8, 5, -90, 160, 16), 1.9))],
        "go-up-symbolic": lambda: arrow("up"),
        "go-down-symbolic": lambda: arrow("down"),
        "go-next-symbolic": lambda: chevron("end"),
        "go-previous-symbolic": lambda: chevron("start"),
        "pan-down-symbolic": lambda: chevron("down"),
        "pan-up-symbolic": lambda: chevron("up"),
        "pan-end-symbolic": lambda: chevron("end"),
        "pan-start-symbolic": lambda: chevron("start"),
        "pan-end-symbolic-rtl": lambda: chevron("start"),
        "pan-start-symbolic-rtl": lambda: chevron("end"),
        "window-close-symbolic": cross,
        "window-minimize-symbolic": lambda: [shape(line([(3.2, 12), (12.8, 12)], STROKE))],
        "window-maximize-symbolic": lambda: [shape(box_outline(3, 3, 10, 10, 1.8), True)],
        "window-restore-symbolic": lambda: [
            shape(line([(5.6, 5.2), (5.6, 2.9), (13.1, 2.9), (13.1, 10.4), (10.8, 10.4)], LINE)),
            shape(box_outline(2.9, 5.6, 7.6, 7.6, 1.6), True)],
    },
    # ------------------------------------------------------------------ the tree
    "places": {
        "folder-symbolic": lambda: [shape(outline(FOLDER), True)],
        # the Staging tool shows machines, pods and containers instead of folders: a rack with its lights, a capsule that holds two
        # boxes, and a cube
        "ogmkdev-machine-symbolic": lambda: [
            shape(box_outline(1.5, 1.5, 13, 5.5), True), shape(box_outline(1.5, 9, 13, 5.5), True),
            shape(disc(4.6, 4.25, 0.9)), shape(disc(4.6, 11.75, 0.9)),
            shape(line([(8, 4.25), (12, 4.25)], 1.2)), shape(line([(8, 11.75), (12, 11.75)], 1.2))],
        "ogmkdev-pod-symbolic": lambda: [
            shape(box(1, 3.5, 14, 9, 4) + box(2.5, 5, 11, 6, 2.5), True),
            shape(box(4.4, 6.4, 3.2, 3.2, 0.6)), shape(box(8.4, 6.4, 3.2, 3.2, 0.6))],
        "ogmkdev-container-symbolic": lambda: [
            shape(outline([(8, 1.3), (14.2, 4.65), (14.2, 11.35), (8, 14.7), (1.8, 11.35), (1.8, 4.65)]), True),
            shape(line([(2.7, 5.15), (8, 8), (13.3, 5.15)], LINE)), shape(line([(8, 8), (8, 13.6)], LINE))],
        "ogmkdev-loose-symbolic": lambda: [
            shape(line([(8, 1.6), (8, 7)], STROKE)), shape(line([(4.6, 4.2), (8, 7.6), (11.4, 4.2)], STROKE)),
            shape(line([(1.8, 8.6), (1.8, 14), (14.2, 14), (14.2, 8.6), (11, 8.6), (10, 10.8), (6, 10.8), (5, 8.6), (1.8, 8.6)],
                       LINE))],
    },
    "mimetypes": {
        "text-x-generic-symbolic": lambda: [
            shape(outline(PAGE), True), shape(line(FOLD, LINE)),
            shape(line([(5.4, 8.2), (10.6, 8.2)], LINE)), shape(line([(5.4, 11.2), (9.4, 11.2)], LINE))],
    },
}


def svg(icon: Icon) -> str:
    paths = "\n".join(f'  <path d="{data}"' + (' fill-rule="evenodd"' if rule == "evenodd" else "") + ' fill="#2e3436"/>'
                      for data, rule in icon)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
            f"{paths}\n</svg>\n")


def render() -> Dict[str, str]:
    """The files of the theme the script draws: path below the theme folder -> text."""
    files = {}
    for context, icons in ICONS.items():
        for name, draw in icons.items():
            files[f"scalable/{context}/{name}.svg"] = svg(draw())
    return files


def main(argument: Sequence[str]) -> int:
    files = render()
    if "--check" in argument:
        different = []
        for name, text in files.items():
            path = os.path.join(THEME, name)
            if not os.path.isfile(path) or open(path, encoding="utf-8").read() != text:
                different.append(name)
        for name in different:
            print(f"differs: {name}")
        return 1 if different else 0
    for name, text in files.items():
        path = os.path.join(THEME, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    print(f"{len(files)} icons written to {THEME}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
