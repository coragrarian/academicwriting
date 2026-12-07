"""Prove ordinary authoring edits on disposable copies of the course."""

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import ROOT

DISCUSSION_EXERCISE = """
### Exercise 10

<!-- agrarian
id: exercise-10
-->

**Instructions:** Choose the option that best describes the purpose of the Discussion section.

- [ ] a) To describe the sampling procedure.
- [x] b) To interpret the findings in relation to previous research.
- [ ] c) To list the raw measurements.
"""

RESULTS_SUBSECTION = """
## Hedging in the Results section

<!-- agrarian
id: hedging-in-the-results-section
-->

Writers often qualify how strongly a result is stated.

### Exercise 1

<!-- agrarian
id: exercise-1
-->

**Instructions:** Choose the more cautious formulation.

- [x] a) The data suggest that yield increased.
- [ ] b) The data prove that yield increased.
"""

ABSTRACT_MODULE = """\
---
id: abstract
title: The Abstract
order: 5
summary: >-
  Summarising a whole study in a single paragraph.
---

# The Abstract

## Purpose of the Abstract

<!-- agrarian
id: purpose-of-the-abstract
-->

An abstract summarises the whole article.

### Exercise 1

<!-- agrarian
id: exercise-1
-->

**Instructions:** Choose the best description of an abstract.

- [x] a) A concise summary of the whole study.
- [ ] b) A list of the references cited.
"""

OVERVIEW_MODULE = """\
---
id: orienting-readers
title: Orienting readers
order: 0
---

# Orienting readers

Read the task before choosing an answer.

## About these activities

<!-- agrarian
id: about-these-activities
-->

The activities use examples from research articles.
"""

METHODS_EXERCISE = """\
### Exercise 2

<!-- agrarian
id: choosing-a-methods-heading
-->

**Instructions:** Which heading is common for this section?

- [x] a) Materials and Methods
- [ ] b) Literature Review
"""


def _unique_split(text: str, anchor: str, path: Path) -> tuple[str, str]:
    count = text.count(anchor)
    if count != 1:
        pytest.fail(f"{path}: expected one occurrence of {anchor!r}, found {count}")
    before, after = text.split(anchor, maxsplit=1)
    return before, after


def _replace_in(path: Path, *replacements: tuple[str, str]) -> None:
    contents = path.read_text(encoding="utf-8")
    for old, new in replacements:
        before, after = _unique_split(contents, old, path)
        contents = before + new + after
    path.write_text(contents, encoding="utf-8")


def _add_exercise(source: Path) -> None:
    with (source / "discussion.md").open("a", encoding="utf-8") as output:
        output.write(DISCUSSION_EXERCISE)


def _fix_option_text(source: Path) -> None:
    _replace_in(
        source / "methods.md",
        ("personal reflections on the importance", "personal reflections on the relevance"),
    )


def _select_a_different_answer(source: Path) -> None:
    _replace_in(
        source / "methods.md",
        ("- [ ] a) To present the researcher", "- [x] a) To present the researcher"),
        ("- [x] b) To explain how the research", "- [ ] b) To explain how the research"),
    )


def _edit_instructions_and_feedback(source: Path) -> None:
    _replace_in(
        source / "methods.md",
        (
            "This describes interpretation and reflection rather than the main",
            "This option describes interpretation and reflection rather than the main",
        ),
        (
            "Choose the option that best summarises it.",
            "Choose the option that summarises it best.",
        ),
    )


def _add_subsection(source: Path) -> None:
    with (source / "results.md").open("a", encoding="utf-8") as output:
        output.write(RESULTS_SUBSECTION)


def _add_module(source: Path) -> None:
    with (source / "abstract.md").open("x", encoding="utf-8") as output:
        output.write(ABSTRACT_MODULE)


def _remove_exercise(source: Path) -> None:
    path = source / "discussion.md"
    before, _ = _unique_split(path.read_text(encoding="utf-8"), "\n### Exercise 9\n", path)
    path.write_text(before.rstrip() + "\n", encoding="utf-8")


def _rename_module(source: Path) -> None:
    _replace_in(
        source / "methods.md",
        ("title: The Methods section\n", "title: The Methods section of research articles\n"),
        ("\n# The Methods section\n", "\n# The Methods section of research articles\n"),
    )


def _insert_exercise(source: Path) -> None:
    path = source / "methods.md"
    heading = "\n## Purpose of the Methods section\n"
    before, after = _unique_split(path.read_text(encoding="utf-8"), heading, path)
    subsection, divider, following = after.partition("\n## ")
    if not divider:
        pytest.fail(f"{path}: expected a subsection after Purpose of the Methods section")
    for number in (3, 2):
        prefix, suffix = _unique_split(subsection, f"\n### Exercise {number}\n", path)
        subsection = prefix + f"\n### Exercise {number + 1}\n" + suffix
    prefix, suffix = _unique_split(subsection, "\n### Exercise 3\n", path)
    edited = prefix + "\n" + METHODS_EXERCISE + "\n### Exercise 3\n" + suffix
    path.write_text(before + heading + edited + divider + following, encoding="utf-8")


def _add_overview_module(source: Path) -> None:
    with (source / "orienting-readers.md").open("x", encoding="utf-8") as output:
        output.write(OVERVIEW_MODULE)


def _unmark_gap_answer(source: Path) -> None:
    _replace_in(
        source / "methods.md",
        (
            '- <mark class="correct-answer">[3]</mark> then translated',
            "- [3] then translated",
        ),
    )


EDITS: tuple[tuple[str, Callable[[Path], None]], ...] = (
    ("E1", _add_exercise),
    ("E2", _fix_option_text),
    ("E3", _select_a_different_answer),
    ("E4", _edit_instructions_and_feedback),
    ("E5", _add_subsection),
    ("E6", _add_module),
    ("E7", _remove_exercise),
    ("E8", _rename_module),
    ("E9", _insert_exercise),
    ("E10", _add_overview_module),
)


@pytest.fixture
def editable_copy(tmp_path: Path) -> Path:
    """Use stable source anchors for the simulated edits, even after editors publish."""
    copy = tmp_path / "repository"
    shutil.copytree(
        ROOT,
        copy,
        ignore=shutil.ignore_patterns(
            ".git", ".venv", "_site", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
        ),
    )
    shutil.rmtree(copy / "exercises")
    shutil.copytree(copy / "tests/fixtures/snapshot", copy / "exercises")
    return copy


def _run(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(("scenario", "edit"), EDITS, ids=[name for name, _ in EDITS])
def test_representative_editor_edit_passes_the_publish_gate(
    scenario: str, edit: Callable[[Path], None], editable_copy: Path,
) -> None:
    edit(editable_copy / "exercises")
    for command in (
        ("-c", "from agrarian_builder.cli import main; raise SystemExit(main())", "validate"),
        ("build.py", "--output", str(editable_copy.parent / "site")),
        ("-m", "pytest", "-m", "course and not browser", "-q", "-p", "no:cacheprovider"),
    ):
        result = _run(editable_copy, *command)
        assert result.returncode == 0, f"{scenario} {command}:\n{result.stdout}{result.stderr}"


def test_unmarked_gap_answer_fails_validation(editable_copy: Path) -> None:
    _unmark_gap_answer(editable_copy / "exercises")
    result = _run(
        editable_copy, "-c", "from agrarian_builder.cli import main; raise SystemExit(main())",
        "validate",
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert (
        "exercises/methods.md, Purpose of the Methods section, Exercise 2, exercise: "
        "gap [3] has no canonical answer"
    ) in result.stderr
