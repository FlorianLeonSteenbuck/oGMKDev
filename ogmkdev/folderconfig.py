"""Editing the folder configuration of a project: what a click on a folder in the project settings changes.

The folders of a project get their role (source, test, build, artifacts, assets) from the names in the lists of the settings
(``ogmkdev_test_roots`` and the like), from the folder rules (``ogmkdev_folder_rules``, ``NAME=ROLE`` pairs, the first match wins), and
a folder or file is hidden when an entry of ``ogmkdev_exclude`` names it. This module turns "this folder is a test folder", "this one is
not to be shown" or "decide by the names again" into the new texts of those two settings, and says in words what decides now.
It knows no GTK: the explorer of the project settings (``ogmkdev/frame/explorer.py``) calls it, and the tests look at the texts.

A choice is one of ``CHOICES``: ``auto`` (no rule of its own: the names decide), ``none`` (no role, whatever the name), one of the
roles, or ``ignored`` (not in the tree, not indexed, not searched). A rule applies to the folder it names and to everything below it.
"""

from __future__ import annotations

import glob
import os
from typing import Dict, List, NamedTuple, Sequence, Tuple

from .workspace import DEFAULT_EXCLUDES, Workspace, _items

AUTO, NONE, IGNORED = "auto", "none", "ignored"
ROLE_ORDER = ("source", "test", "build", "artifacts", "assets")  # the roles of ``workspace.ROLES``, in the order of the buttons
CHOICES = (AUTO, NONE, *ROLE_ORDER, IGNORED)
RULES_KEY, EXCLUDE_KEY = "ogmkdev_folder_rules", "ogmkdev_exclude"
# the settings the roles and the hiding are made of: the explorer builds its Workspace from their texts
KEYS = ("ogmkdev_source_roots", "ogmkdev_test_roots", "ogmkdev_build_roots", "ogmkdev_artifact_roots", "ogmkdev_asset_roots",
        RULES_KEY, EXCLUDE_KEY)


class Change(NamedTuple):
    """What a choice changes: the new text of every setting that changes, and what the person should know about it."""

    values: Dict[str, str]
    notes: Tuple[str, ...]


def rule_pattern(relative: str) -> str:
    """The pattern of a rule that names exactly this folder (a name with ``*``, ``?`` or ``[`` in it is escaped)."""
    return glob.escape(relative)


def _rule_entries(text: str) -> List[str]:
    return [entry.strip() for entry in text.split(";") if entry.strip()]


def _is_rule_of(entry: str, relative: str) -> bool:
    return entry.partition("=")[0].strip() in (relative, rule_pattern(relative))


def rules_with(text: str, relative: str, choice: str) -> str:
    """The text of the folder rules with the rule of the folder ``relative`` set to ``choice`` (a role, or ``none``); with ``auto`` the
    rule of the folder is dropped. A rule the folder has is replaced, and the new one goes first, so it wins over a pattern that also
    matches. The other entries stay as they are, also the ones that do not parse."""
    entries = [entry for entry in _rule_entries(text) if not _is_rule_of(entry, relative)]
    if choice != AUTO:
        entries.insert(0, f"{rule_pattern(relative)}={choice}")
    return "; ".join(entries)


def excludes_with(text: str, relative: str, hidden: bool, workspace: Workspace, path: str) -> Tuple[str, Tuple[str, ...]]:
    """The text of the ignored folders with the path ``relative`` ignored or shown, and what changes besides it. To ignore is to add
    the path. To show is to drop the entries that hide it, and a name like ``vendor`` or a pattern like ``*.iml`` hides every folder
    or file that matches, so showing one shows them all: the notes say so."""
    entries = list(_items(text))
    if hidden:
        if relative not in entries and not workspace.excluded_by(path):
            entries.append(relative)
        return ",".join(entries), ()
    hiding = set(workspace.excluded_by(path))
    kept = [entry for entry in entries if entry not in hiding]
    notes = tuple(f"'{entry}' is no longer ignored: it hid everything that matches it, not only this one"
                  for entry in sorted(hiding) if "/" not in entry)
    return ",".join(kept), notes


def choice_of(workspace: Workspace, path: str) -> str:
    """The choice a folder or file has now: ``ignored`` when an entry of the ignored folders names it, ``none`` or a role when a rule
    names exactly this folder, ``auto`` otherwise (a role that comes from a name, or from a rule of a folder above, is automatic)."""
    if workspace.excluded_by(path):
        return IGNORED
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return AUTO
    for pattern, rule_role in workspace.rules:
        if pattern in (located[1], rule_pattern(located[1])):
            return rule_role
    return AUTO


DOT_NOTE = "its name starts with a dot: it is never shown, so there is nothing to choose"


def apply_visibility(workspace: Workspace, props: Dict[str, str], path: str, shown: bool) -> Change:
    """What showing or ignoring the folder or file ``path`` changes in the settings, and nothing else: the role the folder has is
    kept, so a folder that is shown again is what it was. A project folder itself and a path outside the project folders change nothing,
    and nor does a dot-folder or dot-file: it is never shown, whatever the settings say."""
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return Change({}, ())
    if workspace.is_dot_hidden(path):
        return Change({}, (DOT_NOTE,))
    old_excludes = props.get(EXCLUDE_KEY, ",".join(DEFAULT_EXCLUDES))
    new_excludes, notes = excludes_with(old_excludes, located[1], not shown, workspace, path)
    return Change({EXCLUDE_KEY: new_excludes} if _items(new_excludes) != _items(old_excludes) else {}, notes)


def apply_choice(workspace: Workspace, props: Dict[str, str], path: str, choice: str) -> Change:
    """What choosing ``choice`` for the folder or file ``path`` changes in the settings (``props`` are their texts now). A project
    folder itself, a path outside the project folders and a dot-folder change nothing. Any choice but ``ignored`` shows what was
    ignored. A file has no role: it takes ``ignored`` and ``auto``."""
    if choice not in CHOICES:
        raise ValueError(f"unknown choice {choice!r}")
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return Change({}, ())
    if workspace.is_dot_hidden(path):
        return Change({}, (DOT_NOTE,))
    is_folder = os.path.isdir(path)
    if not is_folder and choice not in (AUTO, IGNORED):
        return Change({}, ("a file has no role: it can be ignored or shown",))
    visibility = apply_visibility(workspace, props, path, shown=choice != IGNORED)
    values = dict(visibility.values)
    if choice != IGNORED and is_folder:
        old_rules = props.get(RULES_KEY, "")
        new_rules = rules_with(old_rules, located[1], choice)
        if new_rules != old_rules:
            values[RULES_KEY] = new_rules
    return Change(values, visibility.notes)


def describe(workspace: Workspace, path: str) -> str:
    """In words, what decides the role of a folder and whether it is shown: the line under the tree of the explorer."""
    located = workspace.folder_of(path)
    name = os.path.basename(path) or path
    if located is None:
        return f"{name}: outside the folders of the project"
    if located[1] in ("", "."):
        return f"{name}: a folder of the project; the folders below it take their role from the names and the rules"
    role, reason = workspace.decide(path)
    if workspace.is_hidden(path):
        return f"{located[1]}: not shown, {reason}"
    return f"{located[1]}: {role or 'no role'}, shown; {reason}"


def role_labels() -> Sequence[Tuple[str, str]]:
    """(choice, label) in the order of the buttons of the explorer."""
    return ((AUTO, "Automatic"), (NONE, "No role"), ("source", "Source"), ("test", "Test"), ("build", "Build"),
            ("artifacts", "Artifacts"), ("assets", "Assets"), (IGNORED, "Ignored"))
