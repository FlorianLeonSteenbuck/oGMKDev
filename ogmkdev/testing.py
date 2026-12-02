"""Unit tests of a folder: the runners that find them, the service that runs them, and the reports they give.

``find_runners`` looks at the files of a folder and names one runner for each kind of test: PHPUnit, CasperJS, PhantomJS (one
run per script), Python (pytest, or the unittest files through ``junit_unittest.py``), Node (``node --test``), Go
(``go test``), Rust (``cargo test``) and Java (Maven or Gradle). A runner whose command is not installed is still listed,
with the reason, so the list shows what could not run. ``TestService`` runs the runners one after another in a thread of its
own (see service.py): a run can be cancelled, which ends its process group, and each finished run goes to ``on_result`` at
once. A run is read from the report file its command writes (JUnit or xUnit XML), from its output (TAP, the JSON events of
``go test``, the lines of ``cargo test``), or from its exit code (a script).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import processes
from .service import Cancelled, Service

PASS, FAIL, ERROR, SKIP = "pass", "fail", "error", "skip"
OUTPUT_LIMIT = 200_000
SKIP_DIRS = frozenset({".git", "node_modules", "vendor", "__pycache__", "target", "build", "dist", "venv", ".venv",
                       "out", "bin", "obj"})
CASPER_MARKERS = ("casper.test.begin",)
PHANTOM_MARKERS = ("phantom.exit", "require('webpage')", 'require("webpage")')


@dataclass
class Case:
    suite: str
    name: str
    status: str
    message: str = ""
    seconds: float = 0.0
    file: str = ""
    line: int = 0


@dataclass
class Runner:
    name: str
    folder: str
    argv: List[str] = field(default_factory=list)  # the command; "{report}" in it is the report file of the run
    report: str = "exit"  # junit, xunit, tap, gojson, cargo, exit or junit-dir
    problem: str = ""  # why it cannot run: the command is missing, or the folder has nothing to run
    report_dir: str = ""  # junit-dir: the folder of the reports, relative to the runner's folder


@dataclass
class RunResult:
    runner: Runner
    cases: List[Case] = field(default_factory=list)
    exit_code: Optional[int] = None
    output: str = ""
    problem: str = ""  # set when the run did not happen, could not start, or was cancelled


# ------------------------------------------------------------------------------------------------------------ finding

def _files(folder: str, suffixes: Tuple[str, ...]) -> List[str]:
    found: List[str] = []
    for directory, subdirs, names in os.walk(folder):
        subdirs[:] = [name for name in subdirs if name not in SKIP_DIRS and not name.startswith(".")]
        found.extend(os.path.join(directory, name) for name in names if name.endswith(suffixes))
    return sorted(found)


def _mentions(path: str, needles: Sequence[str]) -> bool:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read(300_000)
    except OSError:
        return False
    return any(needle in text for needle in needles)


def _is_python_test(path: str) -> bool:
    name = os.path.basename(path)
    return name.startswith("test_") or name.endswith("_test.py") or name == "tests.py"


def find_runners(folder: str, which: Callable[[str], Optional[str]] = shutil.which) -> List[Runner]:
    """The runners of the folder, one for each kind of test it has; none when it has no tests."""
    folder = os.path.abspath(folder)
    found: List[Runner] = []
    for detect in (_phpunit, _casper, _phantom, _python, _node, _go, _rust, _java):
        found.extend(detect(folder, which))
    return found


def _phpunit(folder: str, which) -> List[Runner]:
    configured = any(os.path.isfile(os.path.join(folder, name)) for name in ("phpunit.xml", "phpunit.xml.dist"))
    local = os.path.join(folder, "vendor", "bin", "phpunit")
    if not configured and not os.path.isfile(local):
        return []
    command = local if os.path.isfile(local) else which("phpunit")
    if not command:
        return [Runner("PHPUnit", folder, [], "junit", "phpunit is not installed (composer require --dev phpunit/phpunit)")]
    return [Runner("PHPUnit", folder, [command, "--log-junit={report}"], "junit")]


def _casper(folder: str, which) -> List[Runner]:
    files = [path for path in _files(folder, (".js",)) if _mentions(path, CASPER_MARKERS)]
    if not files:
        return []
    command = which("casperjs")
    if not command:
        return [Runner("CasperJS", folder, [], "xunit", "casperjs is not installed")]
    return [Runner("CasperJS", folder, [command, "test", "--xunit={report}", *files], "xunit")]


def _phantom(folder: str, which) -> List[Runner]:
    files = [path for path in _files(folder, (".js",))
             if _mentions(path, PHANTOM_MARKERS) and not _mentions(path, CASPER_MARKERS)]
    if not files:
        return []
    command = which("phantomjs")
    if not command:
        return [Runner("PhantomJS", folder, [], "exit", "phantomjs is not installed")]
    return [Runner(f"PhantomJS {os.path.relpath(path, folder)}", folder, [command, path], "exit") for path in files]


def _python(folder: str, which) -> List[Runner]:
    tests = [path for path in _files(folder, (".py",)) if _is_python_test(path)]
    pytest_setup = any(os.path.isfile(os.path.join(folder, name)) for name in ("pytest.ini", "conftest.py")) \
        or _mentions(os.path.join(folder, "pyproject.toml"), ("[tool.pytest",))
    if not tests and not pytest_setup:
        return []
    python = which("python3") or sys.executable
    if pytest_setup:
        command = which("pytest")
        argv = [command, "--junitxml={report}"] if command else [python, "-m", "pytest", "--junitxml={report}"]
        return [Runner("pytest", folder, argv, "junit")]
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "junit_unittest.py")
    return [Runner("unittest", folder, [python, "-I", script, "--junit={report}", folder], "junit")]


def _node(folder: str, which) -> List[Runner]:
    tests = [path for path in _files(folder, (".js", ".mjs", ".cjs"))
             if re.search(r"\.(test|spec)\.(m|c)?js$", path) or os.sep + "test" + os.sep in path]
    tests = [path for path in tests if not _mentions(path, CASPER_MARKERS + PHANTOM_MARKERS)]
    if not tests:
        return []
    command = which("node")
    if not command:
        return [Runner("Node test", folder, [], "tap", "node is not installed")]
    return [Runner("Node test", folder, [command, "--test", "--test-reporter=tap", *tests], "tap")]


def _go(folder: str, which) -> List[Runner]:
    if not os.path.isfile(os.path.join(folder, "go.mod")):
        return []
    command = which("go")
    if not command:
        return [Runner("go test", folder, [], "gojson", "go is not installed")]
    return [Runner("go test", folder, [command, "test", "-json", "./..."], "gojson")]


def _rust(folder: str, which) -> List[Runner]:
    if not os.path.isfile(os.path.join(folder, "Cargo.toml")):
        return []
    command = which("cargo")
    if not command:
        return [Runner("cargo test", folder, [], "cargo", "cargo is not installed")]
    return [Runner("cargo test", folder, [command, "test", "--no-fail-fast"], "cargo")]


def _java(folder: str, which) -> List[Runner]:
    if os.path.isfile(os.path.join(folder, "pom.xml")):
        wrapper = os.path.join(folder, "mvnw")
        command = wrapper if os.path.isfile(wrapper) else which("mvn")
        report_dir = os.path.join("target", "surefire-reports")
        if not command:
            return [Runner("Maven", folder, [], "junit-dir", "mvn is not installed", report_dir)]
        return [Runner("Maven", folder, [command, "-B", "test"], "junit-dir", "", report_dir)]
    if any(os.path.isfile(os.path.join(folder, name)) for name in ("build.gradle", "build.gradle.kts")):
        wrapper = os.path.join(folder, "gradlew")
        command = wrapper if os.path.isfile(wrapper) else which("gradle")
        report_dir = os.path.join("build", "test-results", "test")
        if not command:
            return [Runner("Gradle", folder, [], "junit-dir", "gradle is not installed", report_dir)]
        return [Runner("Gradle", folder, [command, "test"], "junit-dir", "", report_dir)]
    return []


# ------------------------------------------------------------------------------------------------------------ reading

def _seconds(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _number(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def parse_junit(text: str, suite: str = "") -> List[Case]:
    """The cases of a JUnit or xUnit report (PHPUnit, pytest, Maven, Gradle, CasperJS, the unittest runner)."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as problem:
        return [Case(suite or "report", "the report cannot be read", ERROR, str(problem))]
    cases: List[Case] = []
    for node in root.iter("testcase"):
        status, message = PASS, ""
        for child in node:
            if child.tag in ("failure", "error", "skipped"):
                status = {"failure": FAIL, "error": ERROR, "skipped": SKIP}[child.tag]
                message = child.get("message") or (child.text or "").strip()
        cases.append(Case(node.get("classname") or node.get("class") or suite, node.get("name", ""), status, message,
                          _seconds(node.get("time")), node.get("file", ""), _number(node.get("line"))))
    return cases


TAP_RESULT = re.compile(r"^\s*(not ok|ok)\s+\d+\s*(?:-\s*)?(.*)$")


def parse_tap(text: str) -> List[Case]:
    """The cases of TAP output (``node --test --test-reporter=tap``); a subtest line names the file they belong to."""
    cases: List[Case] = []
    suite = ""
    for line in text.splitlines():
        if line.startswith("# Subtest:"):
            suite = line.split(":", 1)[1].strip()
            continue
        match = TAP_RESULT.match(line)
        if match:
            name = match.group(2)
            directive = name.lower()
            skipped = "# skip" in directive or "# todo" in directive
            name = re.sub(r"\s*#.*$", "", name).strip()
            status = SKIP if skipped else (PASS if match.group(1) == "ok" else FAIL)
            cases.append(Case(suite, name or f"test {len(cases) + 1}", status))
        elif "error:" in line and cases and cases[-1].status == FAIL and not cases[-1].message:
            cases[-1].message = line.split("error:", 1)[1].strip().strip("'\"")
    return cases


GO_STATUS = {"pass": PASS, "fail": FAIL, "skip": SKIP}


def parse_go_json(text: str) -> List[Case]:
    """The cases of ``go test -json``: one event per line; a package that fails without a test is one case of its own."""
    statuses: Dict[Tuple[str, str], str] = {}
    seconds: Dict[Tuple[str, str], float] = {}
    output: Dict[Tuple[str, str], List[str]] = {}
    order: List[Tuple[str, str]] = []
    package_failed: List[str] = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        key = (event.get("Package", ""), event.get("Test", ""))
        action = event.get("Action", "")
        if action == "output":
            output.setdefault(key, []).append(event.get("Output", ""))
        elif action in GO_STATUS and key[1]:
            if key not in statuses:
                order.append(key)
            statuses[key] = GO_STATUS[action]
            seconds[key] = _seconds(event.get("Elapsed"))
        elif action == "fail":
            package_failed.append(key[0])
    cases = []
    for key in order:
        package, test = key
        status = statuses[key]
        message = "".join(output.get(key, []))[-2000:] if status != PASS else ""
        cases.append(Case(package, test, status, message, seconds.get(key, 0.0)))
    tested = {package for package, _test in order}
    for package in dict.fromkeys(package_failed):  # a package that failed without any test: a build error or a crash
        if package not in tested:
            cases.append(Case(package, "(package)", FAIL, "".join(output.get((package, ""), []))[-2000:]))
    return cases


CARGO_RESULT = re.compile(r"^test (.+?) \.\.\. (ok|FAILED|ignored)\b")


def parse_cargo(text: str) -> List[Case]:
    """The cases of ``cargo test``: the line of each test ends with ok, FAILED or ignored."""
    cases: List[Case] = []
    for line in text.splitlines():
        match = CARGO_RESULT.match(line.strip())
        if match:
            status = {"ok": PASS, "FAILED": FAIL, "ignored": SKIP}[match.group(2)]
            cases.append(Case("cargo", match.group(1), status))
    return cases


def _report_cases(runner: Runner, report: str, output: str, code: Optional[int], started: float) -> List[Case]:
    if runner.report in ("junit", "xunit"):
        if not os.path.isfile(report):
            return [Case(runner.name, "no report", ERROR, f"the command wrote no report (exit {code})\n{output[-1500:]}")]
        with open(report, encoding="utf-8", errors="replace") as handle:
            return parse_junit(handle.read(), runner.name)
    if runner.report == "junit-dir":
        directory = os.path.join(runner.folder, runner.report_dir)
        cases: List[Case] = []
        if os.path.isdir(directory):
            for name in sorted(os.listdir(directory)):
                path = os.path.join(directory, name)
                if name.endswith(".xml") and os.path.getmtime(path) >= started - 1:
                    with open(path, encoding="utf-8", errors="replace") as handle:
                        cases.extend(parse_junit(handle.read(), name[:-4]))
        if not cases:
            return [Case(runner.name, "no report", ERROR, f"no test report was written (exit {code})\n{output[-1500:]}")]
        return cases
    if runner.report == "exit":
        status = PASS if code == 0 else FAIL
        return [Case(runner.name, runner.name, status, output[-2000:] if status == FAIL else "")]
    if runner.report == "tap":
        cases = parse_tap(output)
    elif runner.report == "gojson":
        cases = parse_go_json(output)
    else:
        cases = parse_cargo(output)
    if not cases and code not in (0, None):
        return [Case(runner.name, "no results", ERROR, output[-1500:])]
    return cases


# ------------------------------------------------------------------------------------------------------------ running

def _collect(stream, chunks: List[str]) -> None:
    for raw in iter(lambda: stream.read(4096), b""):
        chunks.append(raw.decode("utf-8", errors="replace"))


def run_runner(runner: Runner, cancel: Optional[threading.Event] = None) -> RunResult:
    """Runs one runner in a process group of its own and reads what it reports. A cancel ends the group at once."""
    if runner.problem or not runner.argv:
        return RunResult(runner, problem=runner.problem or "nothing to run")
    temp = tempfile.mkdtemp(prefix="ogmkdev-tests-")
    started = time.time()
    try:
        report = os.path.join(temp, "report.xml")
        argv = [part.replace("{report}", report) for part in runner.argv]
        chunks: List[str] = []
        process = subprocess.Popen(argv, cwd=runner.folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        reader = threading.Thread(target=_collect, args=(process.stdout, chunks), daemon=True)
        reader.start()
        cancelled = False
        while process.poll() is None:
            if cancel is not None and cancel.is_set():
                cancelled = True
                processes.terminate_group(process.pid)
                break
            time.sleep(0.05)
        process.wait()
        reader.join(timeout=5)
        process.stdout.close()
        output = "".join(chunks)[-OUTPUT_LIMIT:]
        if cancelled:
            return RunResult(runner, exit_code=process.returncode, output=output, problem="cancelled")
        return RunResult(runner, _report_cases(runner, report, output, process.returncode, started),
                         process.returncode, output)
    except OSError as problem:
        return RunResult(runner, problem=f"could not start {runner.argv[0]}: {problem}")
    finally:
        shutil.rmtree(temp, ignore_errors=True)


class TestService(Service):
    """The unit tests as a service: the runners run one after another in a thread of their own. A cancelled run ends its
    process group; ``on_result`` hears each run as it finishes (from the job's thread, so the GUI hands it over)."""

    label = "Tests"

    def __init__(self, deliver, progress=None, on_result: Optional[Callable[[RunResult], None]] = None):
        super().__init__(deliver, progress)
        self.on_result = on_result

    def run(self, cancel: threading.Event, runners: Sequence[Runner]) -> List[RunResult]:
        self.progress.expect(len(runners))
        results: List[RunResult] = []
        for runner in runners:
            if cancel.is_set():
                raise Cancelled("the test run was cancelled")
            result = run_runner(runner, cancel)
            if cancel.is_set():
                raise Cancelled("the test run was cancelled")
            results.append(result)
            if self.on_result is not None:
                self.on_result(result)
            self.progress.step()
        return results


def counts(results: Iterable[RunResult]) -> Dict[str, int]:
    """How many cases of each status the runs have: pass, fail, error and skip."""
    totals = {PASS: 0, FAIL: 0, ERROR: 0, SKIP: 0}
    for result in results:
        for case in result.cases:
            totals[case.status] = totals.get(case.status, 0) + 1
    return totals
