"""Runs the unittest tests of a folder and writes a JUnit XML report:

    python -I junit_unittest.py --junit=REPORT FOLDER [-k PATTERN]...

The test files are the test_*.py, *_test.py and tests.py files of the folder, outside hidden, build and dependency folders.
Each file is loaded by its path, so folders without __init__.py work too; a file that does not load is one error. The exit
code is 1 when a test failed, errored or did not load. With -k only the tests whose id matches a pattern run, as with
``python -m unittest -k``: a pattern with * is a pattern of fnmatch, any other is a part of the id. The file stands on its own and does not import the IDE: the IDE runs it
and reads the report (ogmkdev/testing.py).
"""

import argparse
import fnmatch
import importlib.util
import os
import re
import sys
import time
import traceback
import unittest
import xml.etree.ElementTree as ElementTree

SKIP_DIRS = {".git", "node_modules", "vendor", "__pycache__", "target", "build", "dist", "venv", ".venv", "out", "bin",
             "obj"}


def is_test_file(name):
    return name.startswith("test_") or name.endswith("_test.py") or name == "tests.py"


def test_files(folder):
    found = []
    for directory, subdirs, names in os.walk(folder):
        subdirs[:] = [name for name in subdirs if name not in SKIP_DIRS and not name.startswith(".")]
        found.extend(os.path.join(directory, name) for name in names if name.endswith(".py") and is_test_file(name))
    return sorted(found)


def load(folder):
    """The suite of every test file, and the files that did not load (path and traceback)."""
    suite = unittest.TestSuite()
    broken = []
    for path in test_files(folder):
        directory = os.path.dirname(path)
        if directory not in sys.path:
            sys.path.insert(0, directory)
        module_name = "ogmkdev_" + re.sub(r"\W", "_", os.path.relpath(path, folder))
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:  # a file that does not load is one failing case, the others still run
            broken.append((path, traceback.format_exc()))
            continue
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    return suite, broken


def matches(test_id, patterns):
    """Whether a test id is one that the patterns of -k want: a pattern with * matches the whole id, another a part of it."""
    return any(fnmatch.fnmatchcase(test_id, pattern) if "*" in pattern else pattern in test_id for pattern in patterns)


def only(suite, patterns):
    """The tests of a suite (and of the suites in it) whose id matches a pattern, in one suite."""
    kept = unittest.TestSuite()
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            kept.addTests(only(test, patterns))
        elif matches(test.id(), patterns):
            kept.addTest(test)
    return kept


class Recorder(unittest.TestResult):
    """Keeps one record per test: (suite, name, status, message, seconds, file)."""

    def __init__(self):
        super().__init__()
        self.records = []
        self._began = {}

    def startTest(self, test):
        super().startTest(test)
        self._began[test.id()] = time.perf_counter()

    def _add(self, test, status, message=""):
        suite, _, name = test.id().rpartition(".")
        module = sys.modules.get(type(test).__module__)
        seconds = time.perf_counter() - self._began.pop(test.id(), time.perf_counter())
        self.records.append((suite, name, status, message, seconds, getattr(module, "__file__", "") or ""))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._add(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, "fail", "".join(traceback.format_exception(*err)))

    def addError(self, test, err):
        super().addError(test, err)
        self._add(test, "error", "".join(traceback.format_exception(*err)))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._add(test, "skip", reason)


def write_report(path, records):
    counts = {"fail": 0, "error": 0, "skip": 0}
    for record in records:
        if record[2] in counts:
            counts[record[2]] += 1
    root = ElementTree.Element("testsuites")
    suite = ElementTree.SubElement(root, "testsuite", {"name": "unittest", "tests": str(len(records)),
                                                       "failures": str(counts["fail"]),
                                                       "errors": str(counts["error"]),
                                                       "skipped": str(counts["skip"])})
    for suite_name, name, status, message, seconds, file_path in records:
        attributes = {"classname": suite_name, "name": name, "time": f"{seconds:.4f}"}
        if file_path:
            attributes["file"] = file_path
        case = ElementTree.SubElement(suite, "testcase", attributes)
        if status in ("fail", "error", "skip"):
            tag = {"fail": "failure", "error": "error", "skip": "skipped"}[status]
            lines = message.strip().splitlines()
            element = ElementTree.SubElement(case, tag, {"message": lines[-1] if lines else status})
            element.text = message
    ElementTree.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the unittest tests of a folder and write a JUnit report.")
    parser.add_argument("--junit", required=True, help="the report file to write")
    parser.add_argument("folder", help="the folder with the test files")
    parser.add_argument("-k", dest="patterns", action="append", default=[], metavar="PATTERN",
                        help="run only the tests whose id matches (a part of the id, or a pattern with *); repeatable")
    args = parser.parse_args(argv)
    folder = os.path.abspath(args.folder)
    suite, broken = load(folder)
    if args.patterns:
        suite = only(suite, args.patterns)
    recorder = Recorder()
    suite.run(recorder)
    records = list(recorder.records)
    for path, text in broken:
        records.append(("import", path, "error", text, 0.0, path))
    write_report(args.junit, records)
    ran = len(records)
    bad = sum(1 for record in records if record[2] in ("fail", "error"))
    print(f"{ran} test(s), {bad} failed or errored", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
