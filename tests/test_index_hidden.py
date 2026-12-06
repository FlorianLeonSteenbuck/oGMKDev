"""Hidden folders, without GTK: what is hidden (``ogmkdev_hide``, a folder such as ``vendor`` or ``include``) is not in the tree and not
searched, but it is indexed, so the classes the project extends or calls resolve; what is ignored is not indexed at all. A hidden file
is not searched for text, not inspected (unless that is asked for), gets no page of the documentation, is not watched, and says so in the
overview of the index."""

import os
import tempfile
import threading
import unittest

from ogmkdev import htmldoc, indexbuild
from ogmkdev.index import ProjectIndex
from ogmkdev.overview import folder_counts
from ogmkdev.workspace import Workspace

SHOP = ("<?php\nnamespace App;\n\nuse Lib\\Base;\n\nclass Shop extends Base\n{\n    public function run()\n    {\n"
        "        return $this->needle();\n    }\n}\n")
BASE = ("<?php\nnamespace Lib;\n\n/**\n * The base of every shop.\n */\nabstract class Base\n{\n    abstract public function run();\n"
        "    public function needle()\n    {\n    }\n}\n")
BROKEN = "<?php\nnamespace Lib;\n\nclass Child extends Nowhere\n{\n}\n"


class HiddenCase(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = os.path.realpath(self._directory.name)
        for relative, text in (("src/Shop.php", SHOP), ("vendor/lib/Base.php", BASE), ("vendor/lib/Child.php", BROKEN),
                               (".git/config", "[core]\n")):
            path = os.path.join(self.root, relative)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)

    def path(self, relative):
        return os.path.join(self.root, relative)

    def workspace(self, hide="vendor", exclude=".git"):
        return Workspace.from_properties([self.root], {"ogmkdev_exclude": exclude, "ogmkdev_hide": hide})

    def index(self, **props):
        workspace = self.workspace(**props)
        return ProjectIndex([self.root], excluded=workspace.is_unindexed, hidden=workspace.is_hidden)

    def names(self, index):
        return {symbol.name for symbol in index.symbols}


class IndexedAllTheSameTests(HiddenCase):
    def test_a_hidden_folder_is_indexed_so_what_the_project_extends_resolves(self):
        index = self.index()
        self.assertIn("Lib\\Base", self.names(index))
        self.assertEqual([self.path("vendor/lib/Base.php")], [symbol.file for symbol in index.definitions("Base")])
        self.assertEqual([], [(symbol.name, parent) for symbol, parent in index.unresolved_supertypes()
                              if symbol.name == "App\\Shop"], "Shop extends Base, which is in the hidden vendor folder")

    def test_an_ignored_folder_is_not_indexed_and_then_what_the_project_extends_is_unknown(self):
        index = self.index(hide="", exclude=".git,vendor")
        self.assertNotIn("Lib\\Base", self.names(index))
        self.assertEqual(["App\\Shop"], [symbol.name for symbol, _parent in index.unresolved_supertypes()
                                         if symbol.name == "App\\Shop"])

    def test_ignored_beats_hidden(self):
        index = self.index(hide="vendor", exclude=".git,vendor")
        self.assertNotIn("Lib\\Base", self.names(index))

    def test_a_dot_folder_is_never_indexed_whatever_is_hidden(self):
        index = self.index(hide=".git")
        self.assertFalse(any(path.startswith(self.path(".git")) for path in index.files))

    def test_the_usages_in_a_hidden_file_are_found_too(self):
        files = {path for path, _line, _column in self.index().references("needle")}
        self.assertEqual({self.path("src/Shop.php"), self.path("vendor/lib/Base.php")}, files)

    def test_without_a_predicate_every_indexed_file_is_shown(self):
        index = ProjectIndex([self.root], excluded=self.workspace(hide="").is_unindexed)
        self.assertFalse(index.is_hidden(self.path("vendor/lib/Base.php")))
        self.assertIn("Lib\\Base", self.names(index))

    def test_a_file_that_is_saved_stays_in_the_index_when_it_is_hidden(self):
        index = self.index()
        with open(self.path("vendor/lib/Base.php"), "a", encoding="utf-8") as handle:
            handle.write("\nclass Extra {}\n")
        self.assertTrue(index.invalidate(self.path("vendor/lib/Base.php")))
        self.assertIn("Extra", {symbol.short for symbol in index.symbols})
        self.assertFalse(self.index(hide="", exclude=".git,vendor").invalidate(self.path("vendor/lib/Base.php")))


class NotSearchedNotInspectedTests(HiddenCase):
    def test_a_hidden_folder_is_not_searched_for_text(self):
        found = {hit.file for hit in self.index().find_in_files("needle")}
        self.assertEqual({self.path("src/Shop.php")}, found)
        every = {hit.file for hit in self.index(hide="").find_in_files("needle")}
        self.assertEqual({self.path("src/Shop.php"), self.path("vendor/lib/Base.php")}, every)

    def test_a_hidden_file_is_not_inspected_but_what_the_shown_files_use_from_it_resolves(self):
        found = self.index().inspect()
        self.assertEqual([], [item for item in found if item.file.startswith(self.path("vendor"))])
        self.assertEqual([], [item for item in found if item.code == "unresolved-supertype"],
                         "Child extends Nowhere, but it is a hidden file: nobody looks at it")
        self.assertEqual([], [item for item in found if item.file == self.path("src/Shop.php") and item.severity == "error"])

    def test_a_hidden_file_is_inspected_when_that_is_asked_for(self):
        found = self.index().inspect(include_hidden=True)
        unresolved = [item for item in found if item.code == "unresolved-supertype"]
        self.assertEqual([self.path("vendor/lib/Child.php")], [item.file for item in unresolved])
        self.assertIn("Nowhere", unresolved[0].message)

    def test_the_hidden_files_of_a_missing_method_are_not_looked_at_either(self):
        index = self.index()
        self.assertEqual([], [symbol.name for symbol, _interface, _method in index.missing_implementations(shown_only=True)
                              if index.is_hidden(symbol.file)])

    def test_a_hidden_file_gets_no_page_of_the_documentation(self):
        out = os.path.join(self.root, "docs-out")
        result = htmldoc.export(self.index(), out)
        pages = sorted(os.listdir(os.path.join(out, "pages")))
        self.assertEqual(["src"], pages)
        self.assertGreaterEqual(result.files, 1)
        every = htmldoc.export(self.index(hide=""), os.path.join(self.root, "docs-all"))
        self.assertGreater(every.files, result.files)


class OverviewAndWatchTests(HiddenCase):
    def test_the_overview_says_which_folder_is_hidden(self):
        rows = {row.label: row for row in folder_counts(self.index(), [self.root])}
        self.assertTrue(rows[f"{os.path.basename(self.root)}/vendor"].hidden)
        self.assertFalse(rows[f"{os.path.basename(self.root)}/src"].hidden)
        self.assertFalse(rows[os.path.basename(self.root)].hidden, "a project folder is never hidden")
        self.assertGreater(rows[f"{os.path.basename(self.root)}/vendor"].symbols, 0, "it is in the index all the same")

    def test_the_folders_that_are_not_shown_are_not_watched(self):
        workspace = self.workspace()
        watched = indexbuild.watched_directories([self.root], workspace.is_hidden)
        self.assertIn(self.path("src"), watched)
        self.assertNotIn(self.path("vendor"), watched)
        self.assertNotIn(self.path("vendor/lib"), watched)

    def test_the_builder_indexes_what_is_hidden_and_watches_what_is_shown(self):
        workspace = self.workspace()
        done = threading.Event()
        seen = {}

        def deliver(index, folders, error):
            seen.update(index=index, folders=folders, error=error)
            done.set()

        builder = indexbuild.IndexBuilder(deliver)
        builder.request([self.root], None, workspace.is_unindexed, None, workspace.is_hidden)
        self.assertTrue(done.wait(30))
        self.assertIsNone(seen["error"])
        self.assertIn("Lib\\Base", self.names(seen["index"]))
        self.assertTrue(seen["index"].is_hidden(self.path("vendor/lib/Base.php")))
        self.assertIn(self.path("src"), seen["folders"])
        self.assertNotIn(self.path("vendor/lib"), seen["folders"])
        builder.shutdown()

    def test_a_cache_with_hidden_files_follows_the_marking(self):
        cache = os.path.join(self.root, "cache", "index.json")
        workspace = self.workspace()
        built = ProjectIndex([self.root], cache_path=cache, excluded=workspace.is_unindexed, hidden=workspace.is_hidden)
        built.save_cache()
        self.assertIn(self.path("vendor/lib/Base.php"), built.files)
        ignored = self.workspace(hide="", exclude=".git,vendor")
        again = ProjectIndex([self.root], cache_path=cache, excluded=ignored.is_unindexed, hidden=ignored.is_hidden)
        self.assertNotIn(self.path("vendor/lib/Base.php"), again.files, "ignored now: the next build drops it from the cache")


if __name__ == "__main__":
    unittest.main()
