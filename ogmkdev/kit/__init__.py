"""Kits: the building blocks of the IDE, each one a small API that stands on its own.

A kit does one job and offers one API for it. The rules, which tests/test_kit_rules.py keeps:

* a kit uses only the standard library: no GTK, no Howl, no module of the application;
* a kit does not import another kit: the facades in ``ogmkdev.manage`` hold the kits together in the application;
* a kit does not run anything by itself: no thread, no timer, no file access at import;
* a kit answers a question with a value (or a ``Failure``), and it does not call back: nothing is an event, nothing is
  a listener. What changes is asked for again.

The kits:

=============  ===================================================================================================
``widgets``    The tool widgets (panels) and where they sit: sides, pinned to a side, shown or hidden.
``windows``    The windows that exist, what kind they are, where they are, and how big.
``dialogs``    Questions to the user as plain data, and the backend that asks them.
``storage``    Named JSON documents and namespaces in them, global or per project.
``settings``   Typed options and the layers their values come from (default, global, project, file).
``menus``      The menu bar and the context menus as a tree that extensions add to.
``interact``   Hover and clicks on the things in the editor, asked of the types themselves.
``channels``   Channels that carry data one item at a time between the parts of the program.
=============  ===================================================================================================
"""

from __future__ import annotations


class Failure(str):
    """The reason something failed, as text. It has no attributes: the text is all there is. A function that can fail
    for an expected reason returns its value or a Failure, and the caller tests with ``isinstance``."""


def failed(reason: str) -> Failure:
    """A failure with its reason."""
    return Failure(reason)


KITS = ("widgets", "windows", "dialogs", "storage", "settings", "menus", "interact", "channels")
