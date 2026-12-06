"""The settings categories of the file tree and of the TODO colours: File Tree holds the folders of the tree, its folder rules,
its ignored and hidden folders and its Git colours; Colors / TODO has one group for the standard style and one for each keyword."""

import unittest

from ogmkdev import settings as settings_module
from ogmkdev import todos


def _node(tree, name):
    for node in tree:
        if node["name"] == name:
            return node
    raise AssertionError(f"no category {name!r}")


class FileTreeCategoryTest(unittest.TestCase):
    def test_the_file_tree_has_folders_rules_ignored_and_hidden_folders_and_git_colours(self):
        file_tree = _node(settings_module.category_tree(), "File Tree")
        self.assertEqual(["Folders", "Git", "Hidden", "Ignored", "Rules"],
                         sorted(node["name"] for node in file_tree["children"]))
        keys = {setting.key for setting in settings_module.SCHEMA if settings_module.in_category(setting, "File Tree")}
        for key in ("ogmkdev_attached_folders", "ogmkdev_test_roots", "ogmkdev_folder_rules", "ogmkdev_exclude", "ogmkdev_hide",
                    "ogmkdev_inspect_hidden", "ogmkdev_git_colors"):
            with self.subTest(key=key):
                self.assertIn(key, keys)

    def test_the_hidden_folders_are_a_list_that_is_empty_and_vendor_stays_ignored_until_it_is_chosen(self):
        hidden = settings_module.SETTINGS_BY_KEY["ogmkdev_hide"]
        self.assertEqual(("File Tree / Hidden", "list", ""), (hidden.group, hidden.kind, hidden.default))
        self.assertIn("vendor", settings_module.SETTINGS_BY_KEY["ogmkdev_exclude"].default.split(","))
        inspect = settings_module.SETTINGS_BY_KEY["ogmkdev_inspect_hidden"]
        self.assertEqual(("off", ("on", "off")), (inspect.default, tuple(inspect.choices)))

    def test_the_attached_folders_are_a_project_setting_in_the_file_tree(self):
        setting = settings_module.SETTINGS_BY_KEY["ogmkdev_attached_folders"]
        self.assertEqual("File Tree / Folders", setting.group)
        self.assertEqual(("project",), tuple(setting.scopes))


class TodoColourCategoryTest(unittest.TestCase):
    def test_colors_todo_has_one_group_for_the_standard_style_and_one_for_each_keyword(self):
        groups = {setting.group for setting in settings_module.SCHEMA if setting.group.startswith("Colors / TODO")}
        expected = {"Colors / TODO / Other keywords"} | {f"Colors / TODO / {keyword}" for keyword in todos.STYLED_KEYWORDS}
        self.assertEqual(expected, groups)

    def test_the_keyword_list_stays_in_the_todo_group(self):
        self.assertEqual("TODO", settings_module.SETTINGS_BY_KEY["ogmkdev_todo_keywords"].group)


if __name__ == "__main__":
    unittest.main()
