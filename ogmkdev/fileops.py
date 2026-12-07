"""Renaming and moving files and folders on the disk, and the checks that come first.

The Files tree's Rename and Move (``ogmkdev/frame/files.py``) call these. Nothing here knows the editors, the tree or the index: it
is the disk, with the refusals that are the same everywhere (a name that holds a slash, an entry that exists already, a folder that is
moved into itself), said in words that the status line and a dialog can show as they are. A refusal is a ``ValueError``; nothing is
ever overwritten, and nothing is changed when a check fails.
"""

from __future__ import annotations

import errno
import os
import shutil
from typing import Optional

MAX_NAME_BYTES = 255  # what the file systems of Linux allow in one name


def check_name(folder: str, name: str, current: str = "") -> Optional[str]:
    """The problem a ``name`` has as the new name of an entry of ``folder`` (``current`` is the name the entry has now), None when it
    is fine. The blanks around the name do not count: the dialog hands the name over without them."""
    name = name.strip()
    if not name:
        return "the name is empty"
    if name in (".", ".."):
        return f"'{name}' is no name"
    if "/" in name or "\\" in name:
        return "a name has no / or \\ in it (Move... puts it in another folder)"
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        return "a name has no control characters in it"
    if len(name.encode("utf-8", "surrogateescape")) > MAX_NAME_BYTES:
        return f"the name is too long (at most {MAX_NAME_BYTES} bytes)"
    if name == current:
        return "that is its name already"
    taken = os.path.join(folder, name)
    if os.path.lexists(taken) and not (current and _differs_in_case_only(os.path.join(folder, current), taken)):
        return f"{name} exists already"
    return None


def _differs_in_case_only(first: str, second: str) -> bool:
    """Whether two paths are one entry under two spellings (a file system that does not tell the cases apart: ``a.txt`` and
    ``A.txt``), so that the second is no other entry that is in the way."""
    if os.path.basename(first).casefold() != os.path.basename(second).casefold():
        return False
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def rename(path: str, name: str) -> str:
    """Gives the file or folder ``path`` the name ``name``, in the folder it is in; the new path. A name that is not fine (see
    ``check_name``), and an entry that is not there any more, raise ``ValueError`` with the reason."""
    path = os.path.abspath(path)
    if not os.path.lexists(path):
        raise ValueError(f"{os.path.basename(path)} is not there any more")
    name = name.strip()
    folder, current = os.path.split(path)
    problem = check_name(folder, name, current)
    if problem:
        raise ValueError(problem)
    target = os.path.join(folder, name)
    try:
        os.rename(path, target)
    except OSError as failure:
        raise ValueError(f"not renamed: {failure.strerror or failure}") from failure
    return target


def check_move(path: str, folder: str) -> Optional[str]:
    """The problem moving ``path`` into ``folder`` has, None when it can be done."""
    path = os.path.abspath(path)
    folder = os.path.abspath(folder)
    name = os.path.basename(path)
    if not os.path.lexists(path):
        return f"{name} is not there any more"
    if not os.path.isdir(folder):
        return f"{folder} is no folder"
    if os.path.realpath(os.path.dirname(path)) == os.path.realpath(folder):
        return f"{name} is in that folder already"
    # the entry itself is not resolved: a link to a folder is moved as the link it is, and may go into the folder it points to
    entry = os.path.join(os.path.realpath(os.path.dirname(path)), name)
    destination = os.path.realpath(folder)
    if os.path.isdir(entry) and not os.path.islink(entry) and (destination == entry or destination.startswith(entry + os.sep)):
        return f"the folder {name} cannot be moved into itself"
    if os.path.lexists(os.path.join(folder, name)):
        return f"{name} exists already in {folder}"
    return None


def move(path: str, folder: str) -> str:
    """Moves the file or folder ``path`` into ``folder``, under the name it has; the new path. A move that cannot be done (see
    ``check_move``) raises ``ValueError`` with the reason. On the same file system it is a rename, so it is quick and whole; on
    another one the entry is copied with its times and permissions, and then removed."""
    path = os.path.abspath(path)
    folder = os.path.abspath(folder)
    problem = check_move(path, folder)
    if problem:
        raise ValueError(problem)
    target = os.path.join(folder, os.path.basename(path))
    try:
        try:
            os.rename(path, target)
        except OSError as failure:
            if failure.errno != errno.EXDEV:
                raise
            shutil.move(path, target)  # the entry goes to another file system: it is copied, then removed
    except OSError as failure:  # shutil.Error is one too
        raise ValueError(f"not moved: {failure.strerror or failure}") from failure
    return target


def relocate(path: str, old: str, new: str) -> str:
    """Where ``path`` is after the entry ``old`` became ``new``: ``path`` itself when it is ``old``, the same place below ``new`` when
    it is below ``old``, else ``path`` as it is (the entry is something else)."""
    if path == old:
        return new
    if path.startswith(old + os.sep):
        return new + path[len(old):]
    return path


def is_below(path: str, folder: str) -> bool:
    """Whether ``path`` is ``folder`` or is inside it."""
    return path == folder or path.startswith(folder + os.sep)
