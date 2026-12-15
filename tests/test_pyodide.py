"""Compare the builder under Pyodide with the builder under CPython, byte for byte.

A browser-based editing tool can only report what Publish Pages would report if
it runs the same code to the same effect. This test runs the unmodified command
line under both interpreters, on separate copies of the frozen course, and
requires identical exit codes, output streams, step summaries and built files.

Under Pyodide the runtime dependencies are the pure-Python files of the exact
versions locked in uv.lock, copied from the current environment, so the
comparison covers the libraries as well as the interpreter. CPython runs with
the environment as installed, as Publish Pages does.
"""

import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, SNAPSHOT_COURSE
from pyodide_driver import RunReport, RunSpec

pytestmark = [pytest.mark.pyodide, pytest.mark.snapshot]

PROJECT_DISTRIBUTION = "agrarian-writing-builder"
PYODIDE_PACKAGE = ROOT / "node_modules/pyodide/package.json"
RUNNER = ROOT / "tests/pyodide_runner.mjs"
DRIVER = ROOT / "tests/pyodide_driver.py"
COMPILED_SUFFIXES = frozenset({".so", ".pyd", ".dylib", ".dll", ".pyc"})
REQUIREMENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

RUNS: list[RunSpec] = [
    {
        "name": "validate the course",
        "argv": ["validate"],
        "edits": [],
        "read": [],
        "hash_folder": None,
    },
    {
        "name": "report a choice list without a correct answer",
        "argv": ["validate", "--annotate", "--summary", "step-summary.md"],
        "edits": [
            {
                "path": "exercises/methods.md",
                "old": "- [x] b) To explain how the research",
                "new": "- [ ] b) To explain how the research",
            }
        ],
        "read": ["step-summary.md"],
        "hash_folder": None,
    },
    {
        "name": "report a placeholder that also has a name",
        "argv": ["validate", "--annotate"],
        "edits": [
            {
                "path": "people.yml",
                "old": "research_team:\n  - placeholder: true\n",
                "new": "research_team:\n  - placeholder: true\n    name: Ana\n",
            }
        ],
        "read": [],
        "hash_folder": None,
    },
    {
        "name": "build the whole site",
        "argv": ["build", "--output", "built-site"],
        "edits": [],
        "read": [],
        "hash_folder": "built-site",
    },
]


def _runtime_distributions() -> list[str]:
    """Return the builder's runtime dependency closure, without optional extras."""
    found: dict[str, str] = {}
    pending = [PROJECT_DISTRIBUTION]
    while pending:
        name = pending.pop()
        for requirement in importlib.metadata.requires(name) or []:
            if "extra ==" in requirement:
                continue
            match = REQUIREMENT_NAME.match(requirement)
            if match is None:
                pytest.fail(f"{name}: cannot read requirement {requirement!r}")
            dependency = importlib.metadata.distribution(match.group()).metadata["Name"]
            if dependency.lower() not in found:
                found[dependency.lower()] = dependency
                pending.append(dependency)
    return sorted(found.values(), key=str.lower)


def _copy_pure_python(destination: Path) -> dict[str, int]:
    """Copy each locked runtime dependency's files except compiled extensions.

    Compiled speed-ups are optional in every current dependency; without them the
    libraries take their pure-Python paths, which is what Pyodide can load.
    """
    copied: dict[str, int] = {}
    for name in _runtime_distributions():
        distribution = importlib.metadata.distribution(name)
        count = 0
        for file in distribution.files or []:
            top = file.parts[0]
            if top.endswith(".dist-info") or top == ".." or "__pycache__" in file.parts:
                continue
            if file.suffix in COMPILED_SUFFIXES:
                continue
            source = Path(distribution.locate_file(file))
            target = destination / Path(*file.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if file.suffix == ".py":
                count += 1
        if count == 0:
            pytest.fail(f"{name}: no Python files found to copy for Pyodide")
        copied[name] = count
    return copied


def _course_tree(destination: Path) -> Path:
    """Lay out the frozen course with the builder, templates and static files."""
    for folder in ("agrarian_builder", "static", "templates"):
        shutil.copytree(
            ROOT / folder,
            destination / folder,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    exercises = destination / "exercises"
    exercises.mkdir()
    for module in sorted(SNAPSHOT_COURSE.glob("*.md")):
        shutil.copyfile(module, exercises / module.name)
    shutil.copyfile(SNAPSHOT_COURSE / "people.yml", destination / "people.yml")
    return destination


def _reports(path: Path) -> dict[str, RunReport]:
    reports: list[RunReport] = json.loads(path.read_text(encoding="utf-8"))
    return {report["name"]: report for report in reports}


def test_runtime_dependency_closure_matches_the_locked_libraries() -> None:
    assert [name.lower() for name in _runtime_distributions()] == [
        "jinja2",
        "markdown-it-py",
        "markupsafe",
        "mdurl",
        "pyyaml",
    ]


def test_checker_and_builder_behave_identically_under_pyodide(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required: install it and run npm ci")
    if not PYODIDE_PACKAGE.is_file():
        pytest.fail("the pinned Pyodide runtime is missing: run npm ci in the repository")

    spec = tmp_path / "runs.json"
    spec.write_text(json.dumps(RUNS), encoding="utf-8")
    packages = tmp_path / "packages"
    _copy_pure_python(packages)

    cpython_report = tmp_path / "cpython.json"
    subprocess.run(
        [
            sys.executable,
            str(DRIVER),
            str(_course_tree(tmp_path / "cpython")),
            str(spec),
            str(cpython_report),
        ],
        check=True,
        timeout=300,
    )
    pyodide_report = tmp_path / "pyodide.json"
    subprocess.run(
        [
            node,
            str(RUNNER),
            str(_course_tree(tmp_path / "pyodide")),
            str(packages),
            str(spec),
            str(pyodide_report),
        ],
        check=True,
        cwd=ROOT,
        timeout=300,
    )

    expected = _reports(cpython_report)
    actual = _reports(pyodide_report)
    assert list(actual) == [run["name"] for run in RUNS]

    # Guard against a vacuous comparison in which both interpreters fail the same way.
    assert expected["validate the course"]["code"] == 0
    missing = expected["report a choice list without a correct answer"]
    assert missing["code"] == 1
    assert "choice list has no correct answer" in missing["stderr"]
    assert "::error file=exercises/methods.md," in missing["stdout"]
    assert "The live site has not changed." in missing["files"]["step-summary.md"]
    placeholder = expected["report a placeholder that also has a name"]
    assert placeholder["code"] == 1
    assert "a placeholder must contain only placeholder: true" in placeholder["stderr"]
    assert "::error file=people.yml," in placeholder["stdout"]
    built = expected["build the whole site"]
    assert built["code"] == 0
    assert "index.html" in built["hashes"]

    for name, report in expected.items():
        assert actual[name] == report, f"{name}: Pyodide and CPython differ"
