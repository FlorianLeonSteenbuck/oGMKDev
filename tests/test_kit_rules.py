"""The kits stay kits: ogmkdev/kit/ holds only the APIs, and each one uses only the standard library."""

import ast
import os
import sys
import unittest

import ogmkdev.kit as kit

KIT_FOLDER = os.path.dirname(kit.__file__)
SHARED = {"Failure", "failed"}  # what the package itself gives every kit


def kit_files():
    return sorted(name for name in os.listdir(KIT_FOLDER) if name.endswith(".py") and name != "__init__.py")


class KitRulesTests(unittest.TestCase):
    def test_the_kits_listed_are_the_modules_there_are(self):
        self.assertEqual(sorted(kit.KITS), [name[:-3] for name in kit_files()])

    def test_a_kit_imports_only_the_standard_library(self):
        for name in kit_files() + ["__init__.py"]:
            with open(os.path.join(KIT_FOLDER, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertIn(alias.name.split(".")[0], sys.stdlib_module_names, f"{name}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0:
                        self.assertIn((node.module or "").split(".")[0], sys.stdlib_module_names,
                                      f"{name}: from {node.module}")
                    else:
                        # the only relative import: the package's own Failure and failed
                        self.assertEqual((node.level, node.module), (1, None), f"{name}: from {'.' * node.level}{node.module}")
                        self.assertTrue({alias.name for alias in node.names} <= SHARED, f"{name}: {[a.name for a in node.names]}")

    def test_a_kit_does_not_import_another_kit(self):
        others = set(kit.KITS)
        for name in kit_files():
            with open(os.path.join(KIT_FOLDER, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), name)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    self.assertNotIn(node.module, others, f"{name} imports the kit {node.module}")

    def test_the_kits_import_without_gtk_or_the_application(self):
        before = set(sys.modules)
        for name in kit.KITS:
            __import__(f"ogmkdev.kit.{name}")
        loaded = {module for module in set(sys.modules) - before if module.split(".")[0] in ("gi", "ogmkdev")}
        self.assertEqual(set(), {module for module in loaded if not module.startswith("ogmkdev.kit")})

    def test_the_manage_folder_holds_no_kit_and_the_kit_folder_no_facade(self):
        manage = os.path.join(os.path.dirname(KIT_FOLDER), "manage")
        facades = {"widgets", "windows", "dialogs", "storage", "settings", "services"}
        # __main__ is only the developer overview (python -m ogmkdev.manage)
        names = {name[:-3] for name in os.listdir(manage)
                 if name.endswith(".py") and name not in ("__init__.py", "__main__.py")}
        self.assertEqual(facades, names)
        self.assertFalse({"services", "manage"} & set(kit.KITS))

    def test_a_facade_stays_out_of_the_toolkit_and_the_frame(self):
        # the facades hold the kits together; what shows them (GTK, Howl) is given in: ogmkdev/frame has the adapters
        manage = os.path.join(os.path.dirname(KIT_FOLDER), "manage")
        for name in sorted(os.listdir(manage)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(manage, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotEqual("gi", alias.name.split(".")[0], f"{name}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    self.assertNotEqual("gi", module.split(".")[0], f"{name}: from {module}")
                    if node.level == 2:  # from ..x import y: the package next to manage
                        self.assertNotIn(module.split(".")[0], ("frame",), f"{name}: from ..{module}")


if __name__ == "__main__":
    unittest.main()
