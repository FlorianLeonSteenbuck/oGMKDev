"""The build stamp: which commit a package was built from, and whether the tree had changes the commit does not have.

The packages are built from the working tree (never from a checkout of a commit), so the stamp is what tells a package that has
a change from one that lacks it. packaging/build-stamp.sh writes it, ogmkdev/buildinfo.py reads it, the About dialog and
``ogmkdev --version`` show it.
"""

import os
import subprocess
import sys
import tempfile
import types
import unittest

from ogmkdev import __version__, buildinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP_SCRIPT = os.path.join(ROOT, "packaging", "build-stamp.sh")
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "init.defaultBranch=main"]


def _git(folder, *arguments):
    subprocess.run([*GIT, "-C", folder, *arguments], check=True, capture_output=True)


def _repository(directory):
    """A repository with one committed file."""
    _git(directory, "init", "-q")
    with open(os.path.join(directory, "a.txt"), "w", encoding="utf-8") as handle:
        handle.write("one\n")
    _git(directory, "add", "a.txt")
    _git(directory, "commit", "-q", "-m", "first")


def _stamp_of(tree):
    """The stamp module that build-stamp.sh writes for ``tree``."""
    text = subprocess.run(["sh", STAMP_SCRIPT, tree], check=True, capture_output=True, text=True).stdout
    module = types.ModuleType("_build")
    exec(compile(text, "_build.py", "exec"), module.__dict__)
    return module


class SummaryTests(unittest.TestCase):
    def test_a_clean_build_names_its_commit(self):
        build = buildinfo.Build(commit="abc123", branch="main", dirty=False, built="2026-12-05T01:02:03Z", source="package")
        self.assertEqual("abc123 on main, clean, built 2026-12-05 01:02:03 UTC", build.summary())
        self.assertEqual("abc123", build.short())

    def test_a_dirty_build_says_how_many_changes_it_has(self):
        build = buildinfo.Build(commit="abc123", branch="main", dirty=True, changed=3, source="package")
        self.assertEqual("abc123 on main, with 3 uncommitted changes", build.summary())
        self.assertEqual("abc123+", build.short())
        self.assertEqual("abc123, with 1 uncommitted change", buildinfo.Build(commit="abc123", dirty=True, changed=1).summary())

    def test_a_checkout_says_so(self):
        build = buildinfo.Build(commit="abc123", branch="main", dirty=False, source="git")
        self.assertTrue(build.summary().endswith("running from a checkout"))

    def test_a_build_without_a_stamp_is_unknown(self):
        build = buildinfo.Build()
        self.assertFalse(build.known)
        self.assertEqual("unknown build (no commit stamp)", build.summary())
        self.assertEqual("unknown build", build.short())

    def test_a_detached_head_has_no_branch_in_the_summary(self):
        self.assertEqual("abc123", buildinfo.Build(commit="abc123", branch="HEAD").summary())


class StampTests(unittest.TestCase):
    def test_a_stamp_module_is_read_as_a_package_build(self):
        stamp = types.SimpleNamespace(COMMIT="abc123", BRANCH="main", DIRTY=True, CHANGED=2, COMMIT_DATE="d",
                                      BUILT="2026-12-05T01:02:03Z")
        build = buildinfo.from_stamp(stamp)
        self.assertEqual(("abc123", "main", True, 2, "package"),
                         (build.commit, build.branch, build.dirty, build.changed, build.source))

    def test_a_stamp_that_does_not_know_is_not_taken_for_clean(self):
        build = buildinfo.from_stamp(types.SimpleNamespace(COMMIT="abc123", DIRTY=None))
        self.assertIsNone(build.dirty)

    def test_the_script_stamps_a_clean_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            _repository(directory)
            stamp = _stamp_of(directory)
            self.assertRegex(stamp.COMMIT, r"^[0-9a-f]{12}$")
            self.assertEqual("main", stamp.BRANCH)
            self.assertIs(stamp.DIRTY, False)
            self.assertEqual(0, stamp.CHANGED)
            self.assertRegex(stamp.BUILT, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_script_counts_modified_and_new_files_because_they_end_up_in_the_package(self):
        with tempfile.TemporaryDirectory() as directory:
            _repository(directory)
            with open(os.path.join(directory, "a.txt"), "a", encoding="utf-8") as handle:
                handle.write("two\n")  # modified, not committed
            with open(os.path.join(directory, "new.txt"), "w", encoding="utf-8") as handle:
                handle.write("new\n")  # new, not committed
            stamp = _stamp_of(directory)
            self.assertIs(stamp.DIRTY, True)
            self.assertEqual(2, stamp.CHANGED)

    def test_the_stamp_file_itself_is_not_a_change(self):
        with tempfile.TemporaryDirectory() as directory:
            _repository(directory)
            os.makedirs(os.path.join(directory, "ogmkdev"))
            with open(os.path.join(directory, ".gitignore"), "w", encoding="utf-8") as handle:
                handle.write("ogmkdev/_build.py\n")
            _git(directory, "add", ".gitignore")
            _git(directory, "commit", "-q", "-m", "ignore the stamp")
            with open(os.path.join(directory, "ogmkdev", "_build.py"), "w", encoding="utf-8") as handle:
                handle.write("COMMIT = 'old'\n")
            self.assertIs(_stamp_of(directory).DIRTY, False)

    def test_a_tree_without_git_has_an_empty_stamp(self):
        with tempfile.TemporaryDirectory() as directory:
            stamp = _stamp_of(directory)
            self.assertEqual("", stamp.COMMIT)
            self.assertIsNone(stamp.DIRTY)
            self.assertFalse(buildinfo.from_stamp(stamp).known)

    def test_a_branch_name_with_a_quote_does_not_break_the_stamp(self):
        with tempfile.TemporaryDirectory() as directory:
            _repository(directory)
            _git(directory, "checkout", "-q", "-b", 'odd"name')
            self.assertEqual('odd"name', _stamp_of(directory).BRANCH)


class CheckoutTests(unittest.TestCase):
    def test_a_checkout_asks_git(self):
        with tempfile.TemporaryDirectory() as directory:
            _repository(directory)
            build = buildinfo.from_git(directory)
            self.assertEqual(("main", False, 0, "git"), (build.branch, build.dirty, build.changed, build.source))
            with open(os.path.join(directory, "a.txt"), "a", encoding="utf-8") as handle:
                handle.write("two\n")
            build = buildinfo.from_git(directory)
            self.assertEqual((True, 1), (build.dirty, build.changed))

    def test_a_folder_without_git_is_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(buildinfo.from_git(directory).known)

    def test_the_running_build_is_known_in_a_checkout_of_the_sources(self):
        # this test runs from the repository, which has .git; a source archive without .git has no stamp and no git
        if not os.path.exists(os.path.join(ROOT, ".git")):
            self.skipTest("not a git checkout")
        self.assertTrue(buildinfo.current().known)


class CommandLineTests(unittest.TestCase):
    def test_version_names_the_version_and_the_build(self):
        done = subprocess.run([sys.executable, "-m", "ogmkdev.frame", "--version"], cwd=ROOT, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertTrue(done.stdout.startswith(f"ogmkdev {__version__} ("), done.stdout)


if __name__ == "__main__":
    unittest.main()
