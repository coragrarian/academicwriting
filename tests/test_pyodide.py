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

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, SNAPSHOT_COURSE
from pyodide_driver import RunReport, RunSpec

from agrarian_builder.studio import pure_python_files, runtime_distributions

pytestmark = [pytest.mark.pyodide, pytest.mark.snapshot]

PYODIDE_PACKAGE = ROOT / "node_modules/pyodide/package.json"
RUNNER = ROOT / "tests/pyodide_runner.mjs"
DRIVER = ROOT / "tests/pyodide_driver.py"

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


def _copy_pure_python(destination: Path) -> None:
    """Copy each locked runtime library as the Studio packages it for Pyodide."""
    for name in runtime_distributions():
        for source, relative in pure_python_files(name):
            target = destination / Path(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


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
