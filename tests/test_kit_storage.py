import json
import os
import tempfile
import unittest

from ogmkdev.kit import Failure
from ogmkdev.kit.storage import Documents, Scopes


class DocumentsTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.documents = Documents(os.path.join(self.root, "store"))

    def test_a_document_that_is_not_there_is_the_default(self):
        self.assertEqual({"a": 1}, self.documents.read("none", {"a": 1}))
        self.assertIsNone(self.documents.read("none"))
        self.assertFalse(os.path.exists(self.documents.folder))  # nothing is made before something is written

    def test_a_document_is_written_whole_and_read_back(self):
        path = self.documents.write("recent", {"folders": ["/a", "/b"], "n": 2})
        self.assertEqual(self.documents.path("recent"), path)
        self.assertEqual({"folders": ["/a", "/b"], "n": 2}, self.documents.read("recent"))
        self.assertEqual(["recent"], self.documents.names())
        self.assertEqual([], [name for name in os.listdir(self.documents.folder) if name.endswith(".tmp")])

    def test_non_ascii_text_stays_readable_in_the_file(self):
        self.documents.write("t", {"name": "Größe"})
        with open(self.documents.path("t"), encoding="utf-8") as handle:
            self.assertIn("Größe", handle.read())

    def test_a_file_that_cannot_be_read_is_not_overwritten(self):
        os.makedirs(self.documents.folder)
        with open(self.documents.path("broken"), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        self.assertIsInstance(self.documents.read("broken"), Failure)
        self.assertIsInstance(self.documents.write("broken", {}), Failure)
        with open(self.documents.path("broken"), encoding="utf-8") as handle:
            self.assertEqual("{not json", handle.read())

    def test_a_value_json_cannot_hold_is_a_failure_and_leaves_the_file(self):
        self.documents.write("x", {"a": 1})
        self.assertIsInstance(self.documents.write("x", {"a": object()}), Failure)
        self.assertEqual({"a": 1}, self.documents.read("x"))

    def test_names_that_could_leave_the_folder_are_refused(self):
        for name in ("../x", "a/b", "", ".hidden", "a..b"):
            self.assertIsInstance(self.documents.read(name), Failure, name)
            self.assertIsInstance(self.documents.write(name, 1), Failure, name)
            self.assertFalse(self.documents.remove(name), name)

    def test_remove_tells_whether_there_was_a_document(self):
        self.documents.write("x", 1)
        self.assertTrue(self.documents.remove("x"))
        self.assertFalse(self.documents.remove("x"))
        self.assertFalse(self.documents.exists("x"))


class NamespaceTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.scopes = Scopes(os.path.join(self.root, "global"), os.path.join(self.root, "project"))

    def test_a_namespace_keeps_keys_in_one_document(self):
        space = self.scopes.namespace("metrics")
        self.assertIsNone(space.get("count"))
        space.set("count", 3)
        space.set("name", "x")
        self.assertEqual(3, space.get("count"))
        self.assertEqual(["count", "name"], space.keys())
        self.assertEqual({"count": 3, "name": "x"}, space.all())
        self.assertTrue(space.delete("count"))
        self.assertFalse(space.delete("count"))
        self.assertEqual(["name"], space.keys())

    def test_the_two_scopes_are_apart(self):
        self.scopes.namespace("n", "global").set("k", "g")
        self.scopes.namespace("n", "project").set("k", "p")
        self.assertEqual("g", self.scopes.namespace("n", "global").get("k"))
        self.assertEqual("p", self.scopes.namespace("n", "project").get("k"))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "global", "n.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "project", "n.json")))

    def test_the_project_scope_needs_a_project(self):
        scopes = Scopes(os.path.join(self.root, "global"))
        self.assertIsInstance(scopes.namespace("n", "project"), Failure)
        scopes.use_project(os.path.join(self.root, "p2"))
        self.assertNotIsInstance(scopes.namespace("n", "project"), Failure)

    def test_a_scope_that_does_not_exist_is_refused(self):
        self.assertIsInstance(self.scopes.namespace("n", "session"), Failure)

    def test_a_document_that_is_no_object_is_a_failure(self):
        self.scopes.documents("project").write("list", [1, 2])
        space = self.scopes.namespace("list")
        self.assertIsInstance(space.all(), Failure)
        self.assertEqual("d", space.get("k", "d"))
        self.assertIsInstance(space.set("k", 1), Failure)
        with open(os.path.join(self.root, "project", "list.json"), encoding="utf-8") as handle:
            self.assertEqual([1, 2], json.load(handle))


if __name__ == "__main__":
    unittest.main()
