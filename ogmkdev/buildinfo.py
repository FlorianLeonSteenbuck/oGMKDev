"""Which build is running: the commit the program was built from, and whether the tree had changes the commit does not have.

A package carries the stamp that packaging/build-stamp.sh wrote into it (ogmkdev/_build.py). A checkout of the sources asks git
instead. The About dialog and ``ogmkdev --version`` show it, so a package that lacks a change can be told from one that has it:
the packages are built from the working tree, never from a checkout of a commit, so a modified or new file ends up in the package
whether it is committed or not.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass(frozen=True)
class Build:
    """The tree a program was built from."""

    commit: str = ""                # short hash; empty when not known
    branch: str = ""
    dirty: Optional[bool] = None    # True: changes the commit does not have; None: not known
    changed: int = 0                # how many modified, staged or new files
    commit_date: str = ""
    built: str = ""                 # when the package was built (UTC, ISO 8601); empty for a checkout
    source: str = "unknown"         # "package" (the stamp), "git" (a checkout) or "unknown"

    @property
    def known(self) -> bool:
        return bool(self.commit)

    def short(self) -> str:
        """The commit for a version line: ``1873a30c64b4`` or ``1873a30c64b4+``, the plus meaning uncommitted changes."""
        if not self.commit:
            return "unknown build"
        return self.commit + ("+" if self.dirty else "")

    def summary(self) -> str:
        """The build in words, for the About dialog and ``--version``."""
        if not self.commit:
            return "unknown build (no commit stamp)"
        text = self.commit
        if self.branch and self.branch != "HEAD":
            text += f" on {self.branch}"
        if self.dirty:
            text += f", with {self.changed} uncommitted change{'' if self.changed == 1 else 's'}"
        elif self.dirty is False:
            text += ", clean"
        if self.built:
            text += f", built {self.built.replace('T', ' ').rstrip('Z')} UTC"
        elif self.source == "git":
            text += ", running from a checkout"
        return text


def from_stamp(stamp) -> Build:
    """The build a stamp module (ogmkdev/_build.py) describes."""
    dirty = getattr(stamp, "DIRTY", None)
    return Build(commit=str(getattr(stamp, "COMMIT", "") or ""), branch=str(getattr(stamp, "BRANCH", "") or ""),
                 dirty=dirty if isinstance(dirty, bool) else None, changed=int(getattr(stamp, "CHANGED", 0) or 0),
                 commit_date=str(getattr(stamp, "COMMIT_DATE", "") or ""), built=str(getattr(stamp, "BUILT", "") or ""),
                 source="package")


def _git(root: str, *arguments: str) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", root, *arguments], capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def from_git(root: str = ROOT) -> Build:
    """The build of a checkout: what git says about the tree the program runs from (unknown without git)."""
    if not os.path.exists(os.path.join(root, ".git")):
        return Build()
    commit = _git(root, "rev-parse", "--short=12", "HEAD")
    if not commit:
        return Build()
    status = _git(root, "status", "--porcelain")
    changed = len([line for line in (status or "").splitlines() if line.strip()])
    return Build(commit=commit, branch=_git(root, "rev-parse", "--abbrev-ref", "HEAD") or "",
                 dirty=None if status is None else changed > 0, changed=changed,
                 commit_date=_git(root, "log", "-1", "--format=%cI", "HEAD") or "", source="git")


def current() -> Build:
    """The build that is running: the package's stamp if it has one, else the checkout it runs from."""
    try:
        from . import _build  # type: ignore[attr-defined]  # written by packaging/build-stamp.sh
    except ImportError:
        return from_git()
    stamp = from_stamp(_build)
    return stamp if stamp.known else from_git()
