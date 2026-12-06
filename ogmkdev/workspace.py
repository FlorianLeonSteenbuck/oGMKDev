"""Workspace: project folders, the folders of each role, and hidden folders.

Configured with the ``ogmkdev_source_roots``, ``ogmkdev_test_roots``, ``ogmkdev_build_roots``,
``ogmkdev_artifact_roots``, ``ogmkdev_asset_roots`` and ``ogmkdev_exclude`` keys (global and project
scope, see :mod:`ogmkdev.settings`). Each list is comma separated. An entry with a slash is a path
relative to its project folder (``src/main``); an entry without one is a folder name that is matched
anywhere in the path (``tests``).

Not shown are the ignored folders and files (``ogmkdev_exclude``, by default IDE configuration such as
``.idea`` and ``*.iml``), the dot-folders and dot-files (except ``.editorconfig``) and the hidden folders and files
(``ogmkdev_hide``, empty by default). An ignored entry or a dot-name is not in the tree, not in the index and not in search: the index
holds what the tree shows. A hidden entry is not in the tree and not in the searches of the files either (quick open, text search, the
TODO list, the inspections), but it is indexed: its classes and functions complete, resolve, are found by name and have usages, so a
folder such as ``vendor`` or ``include`` can stay out of the way and still be known. Ignored beats hidden: a path that both lists name
is not indexed.

A folder rule (``ogmkdev_folder_rules``, ``NAME=ROLE`` pairs) gives a folder its role by the folder's path or name, and it applies to
everything below that folder too. The folder's own rule is looked at first, then the rule of the folder above it, and so on up to the
project folder; at one folder the first rule of the list that matches wins. A rule beats the default names, so ``src=build`` makes
``src/tests`` a build folder, and ``tests=none`` takes the role from ``tests/unit`` as well. ``decide`` says which rule or name gave a
folder its role (or why it has none), and ``excluded_by`` which entries of the ignored folders hide a path: the project settings show
that, and ``ogmkdev/folderconfig.py`` turns a click on a folder into new texts of these settings.
"""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

DEFAULT_EXCLUDES = (".git", "node_modules", "__pycache__", "vendor", ".idea", "*.iml")
DEFAULT_TEST_ROOTS = ("tests", "test", "spec")
DEFAULT_SOURCE_NAMES = ("src", "source", "app", "lib", "include")
DEFAULT_BUILD_NAMES = ("build", "dist", "out", "target", "bin", "obj")
DEFAULT_ARTIFACT_NAMES = ("artifacts", "coverage", "reports", "logs")
DEFAULT_ASSET_NAMES = ("assets", "static", "public", "resources", "images", "fonts")
ROLES = ("test", "source", "build", "artifacts", "assets")


def _items(text: str) -> Tuple[str, ...]:
    result = []
    for part in text.split(","):
        part = part.strip().replace("\\", "/")
        while part.startswith("./"):
            part = part[2:]
        part = part.strip("/")
        if part:
            result.append(part)
    return tuple(result)


FOLDER_ROLES = ("test", "source", "build", "artifacts", "assets", "none")


def _rules(text: str) -> Tuple[Tuple[str, str], ...]:
    """``*_api=build; ui_*=assets`` as ((pattern, role), ...): entries that do not parse are skipped."""
    rules = []
    for entry in text.split(";"):
        pattern, _, role = entry.partition("=")
        pattern, role = pattern.strip(), role.strip().lower()
        if pattern and role in FOLDER_ROLES:
            rules.append((pattern, role))
    return tuple(rules)


@dataclass
class Workspace:
    folders: List[str] = field(default_factory=list)
    source_roots: Tuple[str, ...] = ()
    test_roots: Tuple[str, ...] = DEFAULT_TEST_ROOTS
    excludes: Tuple[str, ...] = DEFAULT_EXCLUDES
    build_roots: Tuple[str, ...] = DEFAULT_BUILD_NAMES
    artifact_roots: Tuple[str, ...] = DEFAULT_ARTIFACT_NAMES
    asset_roots: Tuple[str, ...] = DEFAULT_ASSET_NAMES
    rules: Tuple[Tuple[str, str], ...] = ()  # (pattern, role) of the Custom settings: the first match wins
    hides: Tuple[str, ...] = ()  # hidden, but indexed (ogmkdev_hide): the entries are those of the ignored folders

    @classmethod
    def from_properties(cls, folders: Sequence[str], props: Dict[str, str]) -> "Workspace":
        return cls(
            folders=[os.path.abspath(f) for f in folders],
            source_roots=_items(props.get("ogmkdev_source_roots", "")),
            test_roots=_items(props.get("ogmkdev_test_roots", "tests,test,spec")),
            excludes=_items(props.get("ogmkdev_exclude", ",".join(DEFAULT_EXCLUDES))),
            hides=_items(props.get("ogmkdev_hide", "")),
            build_roots=_items(props.get("ogmkdev_build_roots", ",".join(DEFAULT_BUILD_NAMES))),
            artifact_roots=_items(props.get("ogmkdev_artifact_roots", ",".join(DEFAULT_ARTIFACT_NAMES))),
            asset_roots=_items(props.get("ogmkdev_asset_roots", ",".join(DEFAULT_ASSET_NAMES))),
            rules=_rules(props.get("ogmkdev_folder_rules", "")),
        )

    def folder_of(self, path: str) -> Optional[Tuple[str, str]]:
        absolute = os.path.abspath(path)
        for folder in self.folders:
            if absolute == folder or absolute.startswith(folder + os.sep):
                return folder, os.path.relpath(absolute, folder).replace(os.sep, "/")
        return None

    @staticmethod
    def _matches(relative: str, entry: str) -> bool:
        if "/" in entry:
            return relative == entry or relative.startswith(entry + "/")
        return entry in relative.split("/")

    def _hiding(self, path: str, entries: Optional[Sequence[str]] = None) -> Iterator[str]:
        """The entries of a list (the ignored folders unless ``entries`` is given) that hide ``path``, in the order of the list. An entry
        with a slash is a path and hides it and everything below it; an entry without one is a name or a pattern (``*.iml``) that hides
        any segment of the path it fits."""
        located = self.folder_of(path)
        if located is None:
            return
        _folder, relative = located
        if relative in ("", "."):
            return
        segments = relative.split("/")
        for entry in (self.excludes if entries is None else entries):
            if "/" in entry:
                if relative == entry or relative.startswith(entry + "/"):
                    yield entry
            elif any(fnmatch.fnmatch(segment, entry) for segment in segments):
                yield entry

    def excluded_by(self, path: str) -> Tuple[str, ...]:
        """The entries of the ignored folders that hide ``path``: empty when none does (the project folder itself is never hidden, and a
        dot-folder is hidden, but not by an entry)."""
        return tuple(self._hiding(path))

    def is_excluded(self, path: str) -> bool:
        return next(self._hiding(path), None) is not None

    def hidden_by(self, path: str) -> Tuple[str, ...]:
        """The entries of the hidden folders (``ogmkdev_hide``) that name ``path``, in the order of the list: a path that an entry of the
        ignored folders names too is ignored, and a dot-name is never shown, so this says what the list says, not what is in force
        (``is_concealed`` does)."""
        return tuple(self._hiding(path, self.hides))

    def is_concealed(self, path: str) -> bool:
        """Hidden, but indexed: an entry of the hidden folders names it, and it is neither ignored nor a dot-name."""
        return (next(self._hiding(path, self.hides), None) is not None
                and not self.is_excluded(path) and not self.is_dot_hidden(path))

    def is_dot_hidden(self, path: str) -> bool:
        """Hidden for its name alone: a dot-folder or dot-file (``.editorconfig`` apart) is never shown, whatever the settings say."""
        located = self.folder_of(path)
        if located is None:
            return False
        return any(segment.startswith(".") and segment != ".editorconfig"
                   for segment in located[1].split("/") if segment not in ("", "."))

    def is_unindexed(self, path: str) -> bool:
        """Not in the index: ignored, or a dot-folder or dot-file. What the index drops, and what the folder watchers do not enter."""
        return self.is_excluded(path) or self.is_dot_hidden(path)

    def is_hidden(self, path: str) -> bool:
        """Not shown in the tree and not in the searches of the files: ignored, a dot-folder or dot-file, or hidden (and then indexed)."""
        return self.is_unindexed(path) or self.is_concealed(path)

    def _rule_for(self, relative: str) -> Optional[Tuple[str, str, str]]:
        """The rule that decides the folder ``relative``, as (pattern, role, the folder the rule is from): a rule of the folder itself,
        else one of the folder above it, and so on. At one folder the first rule of the list that fits its path or its name wins."""
        level = relative
        while level:
            name = level.rsplit("/", 1)[-1]
            for pattern, rule_role in self.rules:
                if fnmatch.fnmatch(level, pattern) or fnmatch.fnmatch(name, pattern):
                    return pattern, rule_role, level
            level = level.rpartition("/")[0]
        return None

    def role(self, path: str) -> Optional[str]:
        """The role of a folder: ``test``, ``source``, ``build``, ``artifacts`` or ``assets``.

        A rule decides first (see the top of this module); without one the first matching role of the lists wins, in that order. A folder
        with no role, a hidden folder and a file have none. Source folders default to the common names when ``ogmkdev_source_roots`` is
        empty.
        """
        return self.decide(path)[0]

    def decide(self, path: str) -> Tuple[Optional[str], str]:
        """The role of a path and, in words, what decides it: ``(role, reason)``. A path that has no role says why not (ignored, a dot-folder,
        a file, no rule and no name)."""
        located = self.folder_of(path)
        if located is None:
            return None, "outside the folders of the project"
        relative = located[1]
        if relative in ("", "."):
            return None, "a folder of the project has no role of its own"
        hiding = self.excluded_by(path)
        if hiding:
            return None, "ignored by " + ", ".join(f"'{entry}'" for entry in hiding)
        if self.is_dot_hidden(path):
            return None, "its name starts with a dot, so it is not shown (only .editorconfig is)"
        if self.is_concealed(path):
            return None, "hidden by " + ", ".join(f"'{entry}'" for entry in self.hidden_by(path)) + ", but indexed"
        if not os.path.isdir(path):
            return None, "a file has no role"
        rule = self._rule_for(relative)
        if rule is not None:  # a rule names the folder, or a folder above it, and beats the default names
            pattern, rule_role, level = rule
            text = f"rule '{pattern}={rule_role}'"
            if level != relative:
                text += f", which applies to everything below {level}"
            return (None if rule_role == "none" else rule_role), text
        sources = self.source_roots or DEFAULT_SOURCE_NAMES
        for role, entries in (("test", self.test_roots), ("source", sources), ("build", self.build_roots),
                              ("artifacts", self.artifact_roots), ("assets", self.asset_roots)):
            for entry in entries:
                if self._matches(relative, entry):
                    if entry == relative or entry == relative.rsplit("/", 1)[-1]:
                        return role, f"its name '{entry}' makes it a {role} folder"
                    return role, f"'{entry}' in its path makes it a {role} folder"
        return None, "no rule and no name gives it a role"

    def kind(self, path: str) -> str:
        """``excluded``, ``hidden``, ``test``, ``source`` or ``other`` (outside every folder or not in a root)."""
        if self.is_excluded(path):
            return "excluded"
        if self.is_concealed(path):
            return "hidden"
        located = self.folder_of(path)
        if located is None:
            return "other"
        _folder, relative = located
        if any(self._matches(relative, entry) for entry in self.test_roots):
            return "test"
        if not self.source_roots or any(self._matches(relative, entry) for entry in self.source_roots):
            return "source"
        return "other"

    def excluded_predicate(self):
        """What the index drops paths by (``ProjectIndex(excluded=...)``): the hidden folders are not dropped, they are indexed."""
        return self.is_unindexed


SKIP_NAMES = {".git", "node_modules", "__pycache__"}


def workspace_files(workspace: "Workspace", limit: int = 20000) -> List[str]:
    """Files the tree shows in the workspace folders (for quick open and search)."""
    found: List[str] = []
    for folder in workspace.folders:
        for directory, subdirs, names in os.walk(folder):
            subdirs[:] = [d for d in subdirs if d not in SKIP_NAMES and not workspace.is_hidden(
                os.path.join(directory, d))]
            for name in names:
                path = os.path.join(directory, name)
                if not workspace.is_hidden(path):
                    found.append(path)
                    if len(found) >= limit:
                        return found
    return found
