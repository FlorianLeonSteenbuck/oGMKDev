"""Howl's editor as GTK 4 widgets: loads libhowl.so and hands it containers of the frame."""

from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from typing import FrozenSet, Iterable, List, Optional, Sequence, Tuple

from ..kit.interact import Place, Pointer
from ..templates import escape, unescape

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# A package installs the library and Howl's Lua files elsewhere: the starter sets these variables
HOWL_ROOT = os.environ.get("OGMKDEV_HOWL_ROOT") or os.path.join(ROOT, "howl")
LIBRARY = os.environ.get("OGMKDEV_HOWL_LIBRARY") or os.path.join(HOWL_ROOT, "src", "libhowl.so")

_pythonapi = ctypes.pythonapi
_pythonapi.PyCapsule_GetPointer.restype = ctypes.c_void_p
_pythonapi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]


def raw_pointer(gobject) -> int:
    """The C address of a PyGObject object (the __gpointer__ capsule)."""
    return _pythonapi.PyCapsule_GetPointer(gobject.__gpointer__, None)


@dataclass(frozen=True)
class PointerEvent:
    """Something the mouse did in a Howl editor, as the editors tell it: ``hover`` (it came to another character), ``leave``
    (it is off the text or out of the editor: the ``place`` only has the path) or ``click`` (a gesture that the things under the
    mouse take, or Ctrl+click on a word). ``x`` and ``y`` of the place are the coordinates in the editor's view."""

    kind: str
    place: Place
    modifiers: FrozenSet[str] = frozenset()
    button: int = 0
    presses: int = 0

    @property
    def pointer(self) -> Pointer:
        """The gesture of a click, for the things at its place."""
        return Pointer(self.place, self.modifiers, self.button or 1, self.presses or 1)


def pointer_event(row: str) -> Optional[PointerEvent]:
    """One row of ``Editors.take_pointer``: kind, path, line, column, the first column and the column after the last of the word,
    x, y, button, presses, the modifiers (separated by commas), the word, the text of the line, the mode at the place and the
    mode of the file (the last two may be left out), tab separated; a ``leave`` has the kind and the path only. None for a row
    that is none of these."""
    fields = row.split("\t")
    if fields[0] == "leave":
        return PointerEvent("leave", Place(path=fields[1] if len(fields) > 1 else ""))
    if fields[0] not in ("hover", "click") or len(fields) < 13:
        return None
    numbers = fields[2:10]
    if not all(number.lstrip("-").isdigit() for number in numbers):
        return None
    line, column, first, last, x, y, button, presses = (int(number) for number in numbers)
    place = Place(path=fields[1], line=line, column=column, x=x, y=y, word=fields[11], word_start=first, word_end=last,
                  text=fields[12], mode=fields[13] if len(fields) > 13 else "", host=fields[14] if len(fields) > 14 else "")
    modifiers = frozenset(name for name in fields[10].split(",") if name)
    return PointerEvent(fields[0], place, modifiers, button, presses)


class Editors:
    """The Howl library of this process. One Lua state: every editor belongs to it."""

    def __init__(self, library: str = LIBRARY, root: str = HOWL_ROOT) -> None:
        # RTLD_GLOBAL: the symbols of libhowl.so must be visible to LuaJIT's ffi.C lookups
        self._lib = ctypes.CDLL(library, mode=ctypes.RTLD_GLOBAL)
        self._lib.howl_embed.restype = ctypes.c_int
        self._lib.howl_embed.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_open.restype = ctypes.c_int
        self._lib.howl_open.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self._lib.howl_command.restype = ctypes.c_int
        self._lib.howl_command.argtypes = [ctypes.c_char_p]
        self._lib.howl_theme.restype = ctypes.c_int
        self._lib.howl_theme.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_status.restype = ctypes.c_int
        self._lib.howl_status.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self._lib.howl_files.restype = ctypes.c_int
        self._lib.howl_files.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self._lib.howl_insert.restype = ctypes.c_int
        self._lib.howl_insert.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p]
        self._lib.howl_inspect.restype = ctypes.c_int
        self._lib.howl_inspect.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_edge.restype = ctypes.c_int
        self._lib.howl_edge.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self._lib.howl_templates.restype = ctypes.c_int
        self._lib.howl_templates.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_changes.restype = ctypes.c_int
        self._lib.howl_changes.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_options.restype = ctypes.c_int
        self._lib.howl_change_colours.restype = ctypes.c_int
        self._lib.howl_change_colours.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        self._lib.howl_options.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self._lib.howl_text.restype = ctypes.c_int
        self._lib.howl_text.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        self._lib.howl_breakpoints.restype = ctypes.c_int
        self._lib.howl_breakpoints.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self._lib.howl_close.restype = ctypes.c_int
        self._lib.howl_close.argtypes = [ctypes.c_void_p]
        self._lib.howl_focus.restype = ctypes.c_int
        self._lib.howl_focus.argtypes = [ctypes.c_void_p]
        self._lib.howl_save_as.restype = ctypes.c_int
        self._lib.howl_save_as.argtypes = [ctypes.c_char_p]
        if hasattr(self._lib, "howl_todos"):  # the TODO marks have a source of their own (libhowl built from this source)
            self._lib.howl_todos.restype = ctypes.c_int
            self._lib.howl_todos.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        if hasattr(self._lib, "howl_todo_styles"):  # the styles of the TODO words (an older libhowl keeps its styles)
            self._lib.howl_todo_styles.restype = ctypes.c_int
            self._lib.howl_todo_styles.argtypes = [ctypes.c_char_p]
        if hasattr(self._lib, "howl_syntax"):  # the syntax colours of the Python tokenizers (an older libhowl keeps its lexers)
            self._lib.howl_syntax.restype = ctypes.c_int
            self._lib.howl_syntax.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        if hasattr(self._lib, "howl_style_at"):
            self._lib.howl_style_at.restype = ctypes.c_int
            self._lib.howl_style_at.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        if hasattr(self._lib, "howl_call"):  # functions of the Lua side by name (an older libhowl has none)
            self._lib.howl_call.restype = ctypes.c_int
            self._lib.howl_call.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        self._root = root.encode()
        self.count = 0

    def add(self, container, path: Optional[str] = None) -> bool:
        """Puts a new Howl editor (with ``path`` if given) into ``container`` (a Gtk.Box)."""
        if path and os.path.isdir(path):
            return False  # Howl edits files: a folder is never given to it
        file = os.path.abspath(path).encode() if path else None
        status = self._lib.howl_embed(raw_pointer(container), self._root, file)
        if status == 0:
            self.count += 1
        return status == 0

    def open(self, path: str, line: int = 0, column: int = 0) -> bool:
        """Opens ``path`` in the Howl editor that has the focus (line and column 1-based, 0 for none). A folder is never
        given to Howl: it cannot be edited."""
        if os.path.isdir(path):
            return False
        return self._lib.howl_open(os.path.abspath(path).encode(), line, column) == 0

    def save_as(self, path: str) -> bool:
        """Saves the text of the focused editor to ``path``, which becomes the file of that editor. Howl shows no prompt:
        the frame names the file."""
        return self._lib.howl_save_as(os.path.abspath(path).encode()) == 0

    def command(self, name: str) -> bool:
        """Runs a Howl command ("save", "editor-undo", ...) in the editor that has the focus."""
        return self._lib.howl_command(name.encode()) == 0

    def status(self) -> Optional[dict]:
        """The focused Howl editor: path, line, column, mode, whether it is modified, how many carets it has (the cursor and the
        extra carets of a multiple selection), whether column mode is on and the mode at the cursor (``here``: the mode of the
        part of the text in another language that the cursor is in, else the mode of the file); None if there is no editor."""
        buffer = ctypes.create_string_buffer(4096)
        if self._lib.howl_status(buffer, len(buffer)) != 0:
            return None
        fields = buffer.value.decode("utf-8", "replace").split("\t")
        if len(fields) not in (4, 6, 7) or not fields[0]:  # a library from before the carets was built has 4 fields
            return None
        line, _, column = fields[1].partition(":")
        return {
            "path": fields[0],
            "line": int(line) if line.isdigit() else 1,
            "column": int(column) if column.isdigit() else 1,
            "mode": fields[2],
            "modified": fields[3] == "modified",
            "carets": int(fields[4]) if len(fields) >= 6 and fields[4].isdigit() else 1,
            "column_mode": len(fields) >= 6 and fields[5] == "column",
            "here": fields[6] if len(fields) == 7 else fields[2],
        }

    def changes(self, path: str, rows) -> bool:
        """The change marks of ``path`` in its Howl buffers: rows of (line, kind), kind added, changed or
        deleted. An empty list removes them."""
        lines = [f"{line}\t{kind}" for line, kind in rows]
        return self._lib.howl_changes(os.path.abspath(path).encode(), "\n".join(lines).encode("utf-8")) == 0

    def options(self, path: str, syntax: Optional[bool] = None,
                current_line: Optional[bool] = None) -> Optional[Tuple[bool, bool]]:
        """Sets the display options of the editors that show ``path``: the syntax colours and the highlight of the
        current line; an option that is None stays as it is. Returns the state of the first editor that shows the
        file as (syntax colours shown, current line highlighted), or None when no editor shows it."""
        state = self._lib.howl_options(os.path.abspath(path).encode(),
                                       -1 if syntax is None else int(syntax),
                                       -1 if current_line is None else int(current_line))
        return None if state < 0 else (bool(state & 1), bool(state & 2))

    CURSOR_STYLES = ("line", "block", "underline")

    def cursor_style(self, style: str = "", blink: Optional[int] = None) -> Optional[Tuple[str, int]]:
        """The shape of the cursor of every editor, and of its extra carets (``line``, ``block`` or ``underline``), and the
        blink interval in milliseconds (0 is steady); a part that is left out stays as it is. Returns what holds now as
        (style, interval), None when the library has no such call."""
        answer = self.call("cursor_style", f"{style}\t{'' if blink is None else max(0, int(blink))}")
        fields = (answer or "").split("\t")
        if len(fields) != 2 or fields[0] not in self.CURSOR_STYLES or not fields[1].isdigit():
            return None
        return fields[0], int(fields[1])

    def change_colours(self, added: str, modified: str, deleted: str) -> bool:
        """The colours of the change stripes in the gutters, as #RRGGBB for added, modified and deleted lines."""
        return self._lib.howl_change_colours(added.encode(), modified.encode(), deleted.encode()) == 0

    def todo_styles(self, rows) -> bool:
        """The styles of the TODO words in the editors: rows of (kind, text colour, background colour, bold, italic,
        underline, strikethrough) as #RRGGBB and flags (todos.mark_kind names the kinds). An older libhowl without the
        function keeps its styles."""
        if not hasattr(self._lib, "howl_todo_styles"):
            return False
        lines = [f"{kind}\t{text}\t{background}\t{int(bold)}\t{int(italic)}\t{int(underline)}\t{int(strike)}"
                 for kind, text, background, bold, italic, underline, strike in rows]
        return self._lib.howl_todo_styles("\n".join(lines).encode("utf-8")) == 0

    TEXT_LIMIT = 4 * 1024 * 1024

    def text(self, path: str) -> Optional[str]:
        """The text of the Howl buffer of ``path``; None when no editor shows it or the text is too large."""
        buffer = ctypes.create_string_buffer(self.TEXT_LIMIT)
        if self._lib.howl_text(os.path.abspath(path).encode(), buffer, self.TEXT_LIMIT) != 0:
            return None
        if len(buffer.value) >= self.TEXT_LIMIT - 1:
            return None  # truncated by the buffer
        return buffer.value.decode("utf-8", "replace")

    def hints(self, path: str, rows) -> bool:
        """Error hints of ``path`` in its Howl buffer: rows of (line, start, end, kind, message), columns
        1-based and end exclusive, kind error, warning or hint. An empty list removes them."""
        lines = [f"{line}\t{start}\t{end}\t{kind}\t{' '.join(message.split())}"
                 for line, start, end, kind, message in rows]
        return self._lib.howl_inspect(os.path.abspath(path).encode(), "\n".join(lines).encode("utf-8")) == 0

    def todos(self, path: str, rows) -> bool:
        """The TODO words of ``path`` in its Howl buffer, as marks of their own: rows of (line, start, end, "todo", message)
        as for hints. An empty list removes them. False when the library has no TODO marks (an older build)."""
        if not hasattr(self._lib, "howl_todos"):
            return False
        lines = [f"{line}\t{start}\t{end}\t{kind}\t{' '.join(message.split())}"
                 for line, start, end, kind, message in rows]
        return self._lib.howl_todos(os.path.abspath(path).encode(), "\n".join(lines).encode("utf-8")) == 0

    def syntax(self, path: str, mode: str, spans) -> bool:
        """The syntax colours of ``path`` in the Howl buffers that are in ``mode``: spans of (start, stop, style) in the byte
        offsets of the text, start 1-based and stop after the last byte (ogmkdev.syntax). False when the library has no
        syntax colours: its own lexers colour the text then."""
        if not hasattr(self._lib, "howl_syntax"):
            return False
        rows = [f"{start}\t{stop}\t{style}" for start, stop, style in spans]
        return self._lib.howl_syntax(os.path.abspath(path).encode(), mode.encode(),
                                     "\n".join(rows).encode("utf-8")) == 0

    def style_at(self, path: str, offset: int) -> Optional[str]:
        """The style name at a byte offset (1-based) of the Howl buffer of ``path``; None when there is none."""
        if not hasattr(self._lib, "howl_style_at"):
            return None
        buffer = ctypes.create_string_buffer(64)
        if self._lib.howl_style_at(os.path.abspath(path).encode(), offset, buffer, len(buffer)) != 0:
            return None
        return buffer.value.decode("utf-8", "replace") or None

    def call(self, name: str, argument: str = "") -> Optional[str]:
        """Calls a function of Howl's Lua side by name (HOWL_EMBED_API in application.moon) with a string; its string result,
        None when the library or the function does not exist."""
        if not hasattr(self._lib, "howl_call"):
            return None
        buffer = ctypes.create_string_buffer(65536)
        if self._lib.howl_call(name.encode(), argument.encode("utf-8"), buffer, len(buffer)) != 0:
            return None
        return buffer.value.decode("utf-8", "replace")

    def modified_on_disk(self, path: str) -> bool:
        """Whether the file of the Howl buffer of ``path`` changed on disk since the buffer read or saved it. Howl does not
        overwrite such a file (it has no prompt to ask in): the frame asks first, then saves with save-overwrite."""
        return self.call("modified_on_disk", os.path.abspath(path)) == "1"

    def rename(self, old: str, new: str) -> Optional[int]:
        """The frame renamed or moved ``old`` (a file, or a folder) on the disk to ``new``: the Howl buffers of that file, or of the
        files below that folder, belong to the new path from now on, with their text (also what is not saved), their undo history
        and their marks, and the mode of their new name. How many buffers moved; None when the library has no such call."""
        answer = self.call("rename_file", escape(os.path.abspath(old)) + "\t" + escape(os.path.abspath(new)))
        return int(answer) if answer and answer.isdigit() else None

    def template_state(self, path: str) -> Optional[dict]:
        """The code templates in the Howl editor that shows ``path``: ``popup`` is the trigger of the template that is selected
        in the popup of the templates (None without such a popup) and ``preview`` the text of its box; ``stop`` and ``stops`` tell
        which place of the template that was put in the cursor is at, and how many places there are (0 and 0 without one);
        ``places`` are the texts of the places of that stop (several for places of the same name). None without an editor."""
        row = self.call("template_state", os.path.abspath(path))
        if not row:
            return None
        fields = [unescape(field) for field in row.split("\t")]
        if len(fields) < 4 or not (fields[2].isdigit() and fields[3].isdigit()):
            return None
        return {
            "popup": fields[0] or None,
            "preview": fields[1],
            "stop": int(fields[2]),
            "stops": int(fields[3]),
            "places": fields[4:],
        }

    def completion_state(self, path: str) -> Optional[dict]:
        """The completion popup of the Howl editor that shows ``path``: ``showing`` tells whether it is there, ``selected`` is
        the text of the completion that is selected and ``items`` are the completions, each as (text, description) (the
        description of a completion that has none is ""). None without an editor."""
        row = self.call("completion_state", os.path.abspath(path))
        if not row:
            return None
        fields = [unescape(field) for field in row.split("\t")]
        if len(fields) < 2:
            return None
        items = [(fields[index], fields[index + 1]) for index in range(2, len(fields) - 1, 2)]
        return {"showing": fields[0] == "1", "selected": fields[1], "items": items}

    def view_state(self, path: str) -> Optional[dict]:
        """The view of the editor that shows ``path``: the first and the last visible line, how far the styling goes (the
        last byte that is styled), the number of lines, the last byte of the last visible line, whether the buffer has a lexer
        and how many syntax spans the frame gave it (-1 before they came). None without an editor."""
        fields = (self.call("view_state", os.path.abspath(path)) or "").split("\t")
        if len(fields) != 7 or not all(field.lstrip("-").isdigit() for field in fields):
            return None
        first, last, styled, lines, last_byte, lexer, spans = (int(field) for field in fields)
        return {"first_line": first, "last_line": last, "styled_to": styled, "lines": lines, "last_byte": last_byte,
                "lexer": bool(lexer), "spans": spans}

    def style_now(self, path: str, offset: int) -> Optional[str]:
        """The style at a byte offset (1-based) as the editor has it now: unlike style_at the styling is not made first, so
        it tells what the view shows. None when there is none."""
        return self.call("style_now", f"{os.path.abspath(path)}\t{offset}") or None

    def mode_at(self, path: str, offset: int) -> Optional[str]:
        """The name of the Howl mode at a byte offset (1-based) of the buffer of ``path``: the mode of the file, or the mode of
        the part of the text in another language that the offset is in. None when no editor shows the file."""
        return self.call("mode_at", f"{os.path.abspath(path)}\t{offset}") or None

    def templates(self, path: str, rows: str) -> bool:
        """The code templates of ``path`` for Ctrl+Space in its Howl editors: one row per template,
        "trigger<TAB>body" with the body escaped (see templates.howl_rows). A row "@mode" ends the templates of the language
        before it and begins those of the Howl mode ``mode``: the parts of the file in other languages have their own."""
        return self._lib.howl_templates(os.path.abspath(path).encode(), rows.encode("utf-8")) == 0

    def breakpoints(self) -> List[Tuple[str, int]]:
        """The breakpoints the Howl editors show: (path, line) pairs, lines 1-based, each once."""
        buffer = ctypes.create_string_buffer(65536)
        if self._lib.howl_breakpoints(buffer, len(buffer)) != 0:
            return []
        found: List[Tuple[str, int]] = []
        for row in buffer.value.decode("utf-8", "replace").split("\n"):
            path, _, line = row.partition("\t")
            if path and line.isdigit() and (path, int(line)) not in found:
                found.append((path, int(line)))
        return found

    def close(self, container) -> bool:
        """Releases the Howl editor shown in ``container`` (a Gtk.Box); call it before the container is removed."""
        return self._lib.howl_close(raw_pointer(container)) == 0

    def focus(self, container) -> bool:
        """Gives the keyboard focus to the Howl editor shown in ``container``; Howl then follows that editor."""
        return self._lib.howl_focus(raw_pointer(container)) == 0

    def take_pointer(self, paths: Optional[Sequence[str]] = None) -> List[PointerEvent]:
        """What the mouse did in the Howl editors since the last call, oldest first, each event once: where it rests now
        (only the last place counts, so a fast mouse is no flood) and the clicks that the things under it take. Empty when
        nothing happened or the library has no such call. With ``paths`` only the events of the editors of those files are
        taken (a frame does not take what another window waits for); the others stay queued. Without them every event is
        taken."""
        if paths is not None and not paths:  # no file open: nothing of the mouse is this frame's
            return []
        answer = self.call("take_pointer", "\n".join(os.path.abspath(path) for path in paths or ()))
        if not answer:
            return []
        events = (pointer_event(row) for row in answer.split("\n") if row)
        return [event for event in events if event is not None]

    def pointer_state(self, path: str) -> Optional[dict]:
        """What the Howl editor that shows ``path`` has of the marks the frame gave it (``pointer_marks``): the ``cursor`` that
        the mouse shows, the ``verbs`` of the gestures the things there take and the ``marks``, the stretches that are underlined as
        (line, first column, column after the last). None when the editor has no marks. For tests of the frame."""
        answer = self.call("pointer_state", os.path.abspath(path))
        if not answer:
            return None
        head, *rows = answer.split("\n")
        cursor, _, verbs = head.partition("\t")
        marks = []
        for row in rows:
            fields = row.split("\t")
            if len(fields) == 3 and all(field.isdigit() for field in fields):
                marks.append(tuple(int(field) for field in fields))
        return {"cursor": cursor, "verbs": [verb for verb in verbs.split(",") if verb], "marks": marks}

    def char_xy(self, path: str, line: int, column: int) -> Optional[Tuple[int, int]]:
        """The middle of the character at a line and a column (1-based) of the editor that shows ``path``, in the coordinates of its
        text area (the drawing area ``htextview``); None when there is no such character. For tests of the frame, which point the mouse at it."""
        answer = self.call("char_xy", f"{os.path.abspath(path)}\t{line}\t{column}")
        x, _, y = (answer or "").partition("\t")
        if not (x.lstrip("-").isdigit() and y.lstrip("-").isdigit()):
            return None
        return int(x), int(y)

    def pointer_marks(self, path: str, marks: Iterable[Tuple[int, int, int]], cursor: str = "",
                      verbs: Iterable[str] = ()) -> bool:
        """What the frame found under the mouse in the editor that shows ``path``: the stretches to underline as (line, first
        column, column after the last), the name of the mouse cursor over them (``pointer``; none is the text cursor) and the
        gestures the things there take (``ctrl_click``, ``middle_click`` ...): a click of those goes to the frame, the editor
        leaves it. Marks that came for a place the mouse has left are ignored. Whether an editor took them."""
        rows = [f"{os.path.abspath(path)}\t{cursor}\t{','.join(sorted(verbs))}"]
        rows += [f"{line}\t{start}\t{stop}" for line, start, stop in marks]
        return self.call("pointer_marks", "\n".join(rows)) == "1"

    def set_edge(self, path: str, column: int) -> bool:
        """The edge line at ``column`` in the editors that show ``path`` (0 for none)."""
        return self._lib.howl_edge(os.path.abspath(path).encode(), column) == 0

    def insert_before(self, path: str, line: int, text: str) -> bool:
        """Inserts whole lines in front of a 1-based line of the editor showing ``path``."""
        return self._lib.howl_insert(os.path.abspath(path).encode(), line, text.encode("utf-8")) == 0

    def files(self) -> list:
        """The paths of the files shown in the Howl editors."""
        buffer = ctypes.create_string_buffer(65536)
        if self._lib.howl_files(buffer, len(buffer)) != 0:
            return []
        return [path for path in buffer.value.decode("utf-8", "replace").split("\n") if path]

    def theme(self, name: str, path: str) -> bool:
        """Registers the Howl theme file ``path`` under ``name`` and selects it."""
        return self._lib.howl_theme(name.encode(), os.path.abspath(path).encode()) == 0
