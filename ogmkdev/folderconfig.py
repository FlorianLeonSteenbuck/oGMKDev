"""Editing the folder configuration of a project: what a click on a folder in the project settings changes.

The folders of a project get their role (source, test, build, artifacts, assets) from the names in the lists of the settings
(``ogmkdev_test_roots`` and the like), from the folder rules (``ogmkdev_folder_rules``, ``NAME=ROLE`` pairs, the first match wins), and
a folder or file is not shown when an entry of ``ogmkdev_exclude`` (ignored: not indexed either) or of ``ogmkdev_hide`` (hidden: still
indexed) names it. This module turns "this folder is a test folder", "this one is not to be shown" or "decide by the names again" into
the new texts of those settings, and says in words what decides now. It knows no GTK: the explorer of the project settings
(``ogmkdev/frame/explorer.py``) calls it, and the tests look at the texts.

A choice is one of ``CHOICES``: ``auto`` (no rule of its own: the names decide), ``none`` (no role, whatever the name), one of the
roles, ``hidden`` (not in the tree, not searched, not inspected, but indexed: ``vendor`` and ``include`` stay known) or ``ignored``
(not in the tree, not indexed, not searched). A rule applies to the folder it names and to everything below it.
"""

from __future__ import annotations

import glob
import os
from typing import Dict, List, NamedTuple, Sequence, Tuple

from .workspace import DEFAULT_EXCLUDES, Workspace, _items

AUTO, NONE, HIDDEN, IGNORED = "auto", "none", "hidden", "ignored"
SHOWN = "shown"  # what a folder is when neither list names it (a visibility, not a button)
ROLE_ORDER = ("source", "test", "build", "artifacts", "assets")  # the roles of ``workspace.ROLES``, in the order of the buttons
CHOICES = (AUTO, NONE, *ROLE_ORDER, HIDDEN, IGNORED)
RULES_KEY, EXCLUDE_KEY, HIDE_KEY = "ogmkdev_folder_rules", "ogmkdev_exclude", "ogmkdev_hide"
# the settings the roles and the hiding are made of: the explorer builds its Workspace from their texts
KEYS = ("ogmkdev_source_roots", "ogmkdev_test_roots", "ogmkdev_build_roots", "ogmkdev_artifact_roots", "ogmkdev_asset_roots",
        RULES_KEY, EXCLUDE_KEY, HIDE_KEY)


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


# what the two lists of the folders that are not shown are called in words
WORDS = {EXCLUDE_KEY: "ignored", HIDE_KEY: "hidden"}
DOT_NOTE = "its name starts with a dot: it is never shown, so there is nothing to choose"


def _entries_after(text: str, relative: str, key: str, wanted: str, naming: Sequence[str]) -> Tuple[str, List[str]]:
    """The text of one list of the folders that are not shown, for a path that is to be in the list ``wanted`` (``""`` for none).
    The list that is wanted gets the path unless one of its entries names it already, and any other list drops the entries that name
    it. Returns the new text and the entries that were dropped."""
    entries = list(_items(text))
    if key == wanted:
        if relative not in entries and not naming:
            entries.append(relative)
        return ",".join(entries), []
    dropped = [entry for entry in entries if entry in set(naming)]
    return ",".join(entry for entry in entries if entry not in dropped), dropped


def apply_state(workspace: Workspace, props: Dict[str, str], path: str, state: str) -> Change:
    """What showing, hiding or ignoring the folder or file ``path`` changes in the settings, and nothing else: the role the folder has
    is kept, so a folder that is shown again is what it was. ``state`` is ``SHOWN``, ``HIDDEN`` (not shown and not searched, but
    indexed) or ``IGNORED`` (not indexed either). A path is in one list at most: what puts it in one takes it out of the other. A name
    like ``vendor`` or a pattern like ``*.iml`` names every folder or file that matches, so what drops one drops them all: the notes say
    so. A project folder itself and a path outside the project folders change nothing, and nor does a dot-folder or dot-file: it is
    never shown, whatever the settings say."""
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return Change({}, ())
    if workspace.is_dot_hidden(path):
        return Change({}, (DOT_NOTE,))
    relative = located[1]
    wanted = {IGNORED: EXCLUDE_KEY, HIDDEN: HIDE_KEY}.get(state, "")
    olds = {EXCLUDE_KEY: props.get(EXCLUDE_KEY, ",".join(DEFAULT_EXCLUDES)), HIDE_KEY: props.get(HIDE_KEY, "")}
    naming = {EXCLUDE_KEY: workspace.excluded_by(path), HIDE_KEY: workspace.hidden_by(path)}
    values: Dict[str, str] = {}
    notes: List[str] = []
    for key in (EXCLUDE_KEY, HIDE_KEY):
        new, dropped = _entries_after(olds[key], relative, key, wanted, naming[key])
        if _items(new) != _items(olds[key]):
            values[key] = new
        for entry in dropped:
            if "/" in entry:
                continue  # a path names its own folder and what is below it: nothing else changes
            if entry == relative and wanted:  # the same name now stands in the other list
                notes.append(f"'{entry}' is now {WORDS[wanted]} instead of {WORDS[key]}: it counts for everything that matches it, "
                             "not only this one")
            else:
                notes.append(f"'{entry}' is no longer {WORDS[key]}: it hid everything that matches it, not only this one")
    return Change(values, tuple(notes))


def apply_visibility(workspace: Workspace, props: Dict[str, str], path: str, shown: bool) -> Change:
    """What showing or ignoring the folder or file ``path`` changes (see ``apply_state``): the check mark of a row in the explorer."""
    return apply_state(workspace, props, path, SHOWN if shown else IGNORED)


def choice_of(workspace: Workspace, path: str) -> str:
    """The choice a folder or file has now: ``ignored`` when an entry of the ignored folders names it, ``hidden`` when an entry of the
    hidden folders does, ``none`` or a role when a rule names exactly this folder, ``auto`` otherwise (a role that comes from a name,
    or from a rule of a folder above, is automatic)."""
    if workspace.excluded_by(path):
        return IGNORED
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return AUTO
    if workspace.hidden_by(path) and not workspace.is_dot_hidden(path):
        return HIDDEN
    for pattern, rule_role in workspace.rules:
        if pattern in (located[1], rule_pattern(located[1])):
            return rule_role
    return AUTO


def apply_choice(workspace: Workspace, props: Dict[str, str], path: str, choice: str) -> Change:
    """What choosing ``choice`` for the folder or file ``path`` changes in the settings (``props`` are their texts now). A project
    folder itself, a path outside the project folders and a dot-folder change nothing. Any choice but ``hidden`` and ``ignored`` shows
    what was hidden or ignored. A file has no role: it takes ``hidden``, ``ignored`` and ``auto``."""
    if choice not in CHOICES:
        raise ValueError(f"unknown choice {choice!r}")
    located = workspace.folder_of(path)
    if located is None or located[1] in ("", "."):
        return Change({}, ())
    if workspace.is_dot_hidden(path):
        return Change({}, (DOT_NOTE,))
    is_folder = os.path.isdir(path)
    if not is_folder and choice not in (AUTO, HIDDEN, IGNORED):
        return Change({}, ("a file has no role: it can be hidden, ignored or shown",))
    state = choice if choice in (HIDDEN, IGNORED) else SHOWN
    visibility = apply_state(workspace, props, path, state)
    values = dict(visibility.values)
    if state == SHOWN and is_folder:
        old_rules = props.get(RULES_KEY, "")
        new_rules = rules_with(old_rules, located[1], choice)
        if new_rules != old_rules:
            values[RULES_KEY] = new_rules
    return Change(values, visibility.notes)


LIST_KEYS = tuple(key for key in KEYS if key != RULES_KEY)  # the settings that are lists of names and paths, with commas between


def _relocate(path: str, old: str, new: str) -> str:
    """``path`` with the start ``old`` (a path, whole names) replaced by ``new``; ``path`` itself when it does not start with ``old``."""
    if path == old:
        return new
    if path.startswith(old + "/"):
        return new + path[len(old):]
    return path


def _follow_entry(entry: str, old: str, new: str) -> str:
    """One entry of a list: the path it names, moved. A name or a pattern (no slash in it) names every folder it fits: it stays. A path
    that would become a name (the folder went to the top level) stays too, see ``left_behind``."""
    items = _items(entry)
    if len(items) != 1 or "/" not in items[0]:
        return entry
    moved = _relocate(items[0], old, new)
    return entry if moved == items[0] or "/" not in moved else moved


def _follow_rule(entry: str, old: str, new: str) -> str:
    """One folder rule (``pattern=role``): a pattern that is a path (with the pattern characters of its names escaped or not), moved."""
    pattern, equals, role = entry.partition("=")
    pattern = pattern.strip()
    if "/" not in pattern:
        return entry
    for source, target in ((old, new), (glob.escape(old), glob.escape(new))):
        moved = _relocate(pattern, source, target)
        if moved != pattern:
            return entry if "/" not in moved else f"{moved}{equals}{role.strip()}"
    return entry


def following(props: Dict[str, str], old: str, new: str) -> Dict[str, str]:
    """After the folder or file ``old`` became ``new`` (both as paths below their project folders, with ``/`` between the names), the new
    text of every setting that names it, or something below it, by a path: the roles of the folders, the folder rules, the ignored and
    the hidden folders. The path of ``new`` stands in the place of the path of ``old``, so a folder that was ignored, hidden or marked
    stays so at its new place. A name or a pattern without a slash (``vendor``, ``*.iml``) names every folder it fits, not this one:
    it stays as it is, and so does a path of which only a name would be left (the folder went to the top level: see ``left_behind``).
    Only the settings that change are in the result."""
    values: Dict[str, str] = {}
    for key in LIST_KEYS:
        text = props.get(key, "")
        parts = text.split(",") if text else []
        moved = [_follow_entry(part, old, new) for part in parts]
        if moved != parts:
            values[key] = ",".join(dict.fromkeys(moved))  # an entry that is there already is not in the list twice
    rules = _rule_entries(props.get(RULES_KEY, ""))
    moved_rules = [_follow_rule(entry, old, new) for entry in rules]
    if moved_rules != rules:
        values[RULES_KEY] = "; ".join(moved_rules)
    return values


def left_behind(props: Dict[str, str], old: str, new: str) -> bool:
    """Whether a mark names the folder or file ``old`` by its path, and cannot follow it to ``new``: ``new`` is at the top level of its
    project folder, where an entry is a bare name, and a name marks every folder of that name, not only this one."""
    if "/" in new or "/" not in old:
        return False
    if any(old in _items(props.get(key, "")) for key in LIST_KEYS):
        return True
    patterns = (entry.partition("=")[0].strip() for entry in _rule_entries(props.get(RULES_KEY, "")))
    return any(pattern in (old, glob.escape(old)) for pattern in patterns)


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
            ("artifacts", "Artifacts"), ("assets", "Assets"), (HIDDEN, "Hidden"), (IGNORED, "Ignored"))
