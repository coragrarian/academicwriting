"""Check what agrarian studio packages for the Authoring Studio, without a browser.

These tests use the synthetic course in tests/fixtures/course and the
repository's own code, guides and Studio page files, copied into a temporary
tree laid out like the repository.
"""

import json
import shutil
import subprocess
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from conftest import ROOT, SYNTHETIC_COURSE

from agrarian_builder.studio import (
    STUDIO_MARKER,
    course_kit,
    error_explanations,
    pinned_pyodide,
    pure_python_files,
    runtime_distributions,
    write_studio,
)

TREE_FOLDERS = ("agrarian_builder", "templates", "static", "studio")
TREE_FILES = ("package.json", "EDITING.md", "AUTHORING.md")
RUN_CLI = "from agrarian_builder.cli import main; raise SystemExit(main())"


def _tree(destination: Path) -> Path:
    """Lay out the repository code and guides around the synthetic course."""
    for folder in TREE_FOLDERS:
        shutil.copytree(
            ROOT / folder,
            destination / folder,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in TREE_FILES:
        shutil.copyfile(ROOT / name, destination / name)
    (destination / "exercises").mkdir()
    for module in sorted(SYNTHETIC_COURSE.glob("*.md")):
        shutil.copyfile(module, destination / "exercises" / module.name)
    shutil.copyfile(SYNTHETIC_COURSE / "people.yml", destination / "people.yml")
    return destination


def _names(kit: bytes) -> list[str]:
    with zipfile.ZipFile(BytesIO(kit)) as archive:
        return archive.namelist()


def test_runtime_dependency_closure_is_the_locked_libraries() -> None:
    assert [name.lower() for name in runtime_distributions()] == [
        "jinja2",
        "markdown-it-py",
        "markupsafe",
        "mdurl",
        "pyyaml",
    ]


def test_pure_python_files_leave_out_compiled_extensions() -> None:
    files = [str(relative) for _, relative in pure_python_files("PyYAML")]
    assert "yaml/__init__.py" in files
    assert not [name for name in files if name.endswith((".so", ".pyd", ".pyc"))]
    assert not [name for name in files if ".dist-info/" in name]


def test_error_explanations_put_the_editing_guide_before_the_catalogue() -> None:
    rows = error_explanations(
        (ROOT / "EDITING.md").read_text(encoding="utf-8"),
        (ROOT / "AUTHORING.md").read_text(encoding="utf-8"),
    )
    sources = [row["source"] for row in rows]
    assert sources == sorted(sources, key=lambda source: source != "guide")
    guide = {row["template"]: row for row in rows if row["source"] == "guide"}
    reference = {row["template"] for row in rows if row["source"] == "reference"}
    assert guide["choice list has no correct answer"]["means"] == "All options are unchecked."
    assert set(guide) <= reference
    assert not [row for row in rows if row["template"].startswith("`") or not row["fix"]]


def test_error_explanations_name_the_guide_whose_table_is_missing() -> None:
    authoring = (ROOT / "AUTHORING.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="EDITING.md: heading '### When publishing fails'"):
        error_explanations("# Edit the course\n", authoring)


def test_course_kit_is_reproducible_and_holds_the_course_and_libraries(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "tree")
    kit, course_files, libraries = course_kit(tree)
    again, _, _ = course_kit(tree)
    assert kit == again
    names = _names(kit)
    assert all(name.startswith("course/") for name in names[:course_files])
    assert all(name.startswith("packages/") for name in names[course_files:])
    for expected in (
        "course/agrarian_builder/cli.py",
        "course/templates/about.html",
        "course/static/styles.css",
        "course/exercises/10-second.md",
        "course/people.yml",
        "packages/yaml/__init__.py",
        "packages/markdown_it/__init__.py",
        "packages/jinja2/__init__.py",
    ):
        assert expected in names, expected
    assert not [name for name in names if name.endswith((".so", ".pyc")) or "__pycache__" in name]
    assert not [name for name in names if name.startswith("course/studio/")]
    assert len(libraries) == 5


def test_write_studio_writes_the_page_the_kit_and_its_description(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "tree")
    output = tmp_path / "site" / "studio"
    summary = write_studio(output, root=tree, revision="0123456789abcdef")
    page_files = ("index.html", "studio.js", "studio.css", "vendor/codemirror.js")
    for name in (*page_files, "kit.zip", STUDIO_MARKER):
        assert (output / name).is_file(), name
    description = json.loads((output / "kit.json").read_text(encoding="utf-8"))
    assert description["pyodide"] == pinned_pyodide(tree) == summary.pyodide
    assert description["revision"] == "0123456789abcdef"
    assert description["editable"] == [
        "exercises/00-last.md",
        "exercises/10-second.md",
        "exercises/20-third.md",
        "exercises/30-first.md",
        "people.yml",
    ]
    assert set(description["libraries"]) == set(summary.libraries)
    assert description["explanations"][0]["source"] == "guide"
    assert (output / "kit.zip").stat().st_size == summary.kit_bytes


def test_write_studio_replaces_its_own_output_and_refuses_other_folders(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "tree")
    output = tmp_path / "studio"
    write_studio(output, root=tree)
    (output / "stale.txt").write_text("left over", encoding="utf-8")
    write_studio(output, root=tree)
    assert not (output / "stale.txt").exists()

    other = tmp_path / "other"
    other.mkdir()
    (other / "notes.md").write_text("keep me", encoding="utf-8")
    with pytest.raises(ValueError, match="other: not an Authoring Studio output"):
        write_studio(other, root=tree)
    assert (other / "notes.md").read_text(encoding="utf-8") == "keep me"


def test_pinned_pyodide_requires_an_exact_version(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"devDependencies": {"pyodide": "^314.0.8"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="package.json: devDependencies must pin an exact"):
        pinned_pyodide(tmp_path)


def test_studio_command_writes_the_studio_from_the_working_directory(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "tree")
    result = subprocess.run(
        [sys.executable, "-c", RUN_CLI, "studio", "--output", "out/studio", "--revision", "abc"],
        cwd=tree,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Studio: ")
    assert f"Pyodide {pinned_pyodide(tree)}" in result.stdout
    description = json.loads((tree / "out/studio/kit.json").read_text(encoding="utf-8"))
    assert description["revision"] == "abc"


def test_studio_command_reports_a_folder_it_will_not_replace(tmp_path: Path) -> None:
    tree = _tree(tmp_path / "tree")
    (tree / "taken").mkdir()
    (tree / "taken" / "index.html").write_text("someone else's page", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-c", RUN_CLI, "studio", "--output", "taken"],
        cwd=tree,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert result.stderr == (
        "Studio failed: taken: not an Authoring Studio output; refusing to replace it\n"
    )
