"""The runners against the tools that are installed here: node --test, go test, cargo test and pytest run small projects, and
their reports are read. A test whose tool is missing is skipped."""

import os
import shutil
import tempfile
import unittest

from ogmkdev import testing


def project(files):
    folder = tempfile.mkdtemp(prefix="ogmkdev-lang-")
    for name, text in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return folder


def statuses(result):
    return {case.name: case.status for case in result.cases}


class RealToolTests(unittest.TestCase):
    def run_first(self, folder):
        runners = testing.find_runners(folder)
        self.assertEqual(1, len(runners), [runner.name for runner in runners])
        return testing.run_runner(runners[0])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_node_test_runner_reports_each_test(self):
        folder = project({"test/sum.test.js": (
            "const test = require('node:test');\n"
            "const assert = require('node:assert');\n"
            "test('adds', () => { assert.strictEqual(1 + 1, 2); });\n"
            "test('breaks', () => { assert.strictEqual(1 + 1, 3); });\n")})
        try:
            result = self.run_first(folder)
            self.assertEqual({"adds": "pass", "breaks": "fail"}, statuses(result), result.output[-800:])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipUnless(shutil.which("go"), "go is not installed")
    def test_go_test_runner_reports_each_test(self):
        folder = project({
            "go.mod": "module example.com/calc\n\ngo 1.18\n",
            "calc_test.go": ("package calc\n\nimport \"testing\"\n\n"
                             "func TestAdds(t *testing.T) {\n\tif 1+1 != 2 {\n\t\tt.Fatal(\"bad\")\n\t}\n}\n\n"
                             "func TestBreaks(t *testing.T) {\n\tif 1+1 != 3 {\n\t\tt.Errorf(\"1+1 is %d\", 1+1)\n\t}\n}\n"),
        })
        try:
            result = self.run_first(folder)
            self.assertEqual({"TestAdds": "pass", "TestBreaks": "fail"}, statuses(result), result.output[-800:])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipUnless(shutil.which("cargo"), "cargo is not installed")
    def test_cargo_test_runner_reports_each_test(self):
        folder = project({
            "Cargo.toml": "[package]\nname = \"calc\"\nversion = \"0.1.0\"\nedition = \"2021\"\n",
            "src/lib.rs": ("#[cfg(test)]\nmod tests {\n    #[test]\n    fn adds() { assert_eq!(1 + 1, 2); }\n"
                           "    #[test]\n    fn breaks() { assert_eq!(1 + 1, 3); }\n}\n"),
        })
        try:
            result = self.run_first(folder)
            self.assertEqual({"tests::adds": "pass", "tests::breaks": "fail"}, statuses(result), result.output[-800:])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipUnless(shutil.which("pytest"), "pytest is not installed")
    def test_pytest_runner_reports_each_test_through_its_junit_report(self):
        folder = project({
            "pytest.ini": "[pytest]\n",
            "tests/test_calc.py": ("def test_adds():\n    assert 1 + 1 == 2\n\n"
                                   "def test_breaks():\n    assert 1 + 1 == 3\n"),
        })
        try:
            result = self.run_first(folder)
            self.assertEqual({"test_adds": "pass", "test_breaks": "fail"}, statuses(result), result.output[-800:])
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
