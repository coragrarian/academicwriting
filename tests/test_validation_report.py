"""Check validation reporting through its console and formatting entry points."""

from pathlib import Path

import pytest
from test_cli import run_cli

from agrarian_builder.parser import SourceError
from agrarian_builder.validation_report import annotation, failure_summary

PUBLISHABLE_SECTION = """\
## Section

<!-- agrarian
id: section
-->

### Exercise 1

<!-- agrarian
id: exercise
-->

- [x] Yes
- [ ] No
"""


def test_annotations_escape_data_and_properties_and_choose_the_longest_file_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    source = Path("exercises")
    source.mkdir()
    (source / "part.md").touch()
    path = source / "part.md,100%:details.md"
    path.touch()
    message = f"{path}: first\r\nsecond %0A"
    assert annotation({source / "part.md", path}, SourceError(message)) == (
        "::error file=exercises/part.md%2C100%25%3Adetails.md,title=Course content problem::"
        "exercises/part.md,100%25:details.md: first%0D%0Asecond %250A"
    )


def test_failure_summary_quotes_diagnostics_with_a_longer_fence() -> None:
    assert "\n`````\nfile.md: near ````\n`````\n" in failure_summary(
        SourceError("file.md: near ````")
    )


def test_annotation_omits_file_for_a_directory_diagnostic(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    result = run_cli(tmp_path, "validate", "empty", "--annotate")
    assert result.returncode == 1
    assert result.stdout == (
        "::error title=Course content problem::empty: no Markdown modules found\n"
    )
    assert result.stderr == "Validate failed: empty: no Markdown modules found\n"


def test_validation_can_append_a_success_summary_without_an_annotation(tmp_path: Path) -> None:
    source = tmp_path / "module.md"
    source.write_text("# Module\n\n" + PUBLISHABLE_SECTION, encoding="utf-8")
    summary = tmp_path / "summary.md"
    summary.write_text("Previous step\n\n", encoding="utf-8")
    # A grammar-only check leaves even an invalid team list unread.
    (tmp_path / "people.yml").write_text("coordinators: false\n", encoding="utf-8")
    result = run_cli(tmp_path, "validate", source.name, "--annotate", "--summary", summary)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "Modules: 1; subsections: 1; exercises: 1\nValidated: module.md\n"
    assert result.stderr == ""
    assert summary.read_text(encoding="utf-8") == (
        "Previous step\n\nChecked 1 module, 1 subsection and 1 exercise.\n"
    )


def test_validation_keeps_the_plain_diagnostic_without_reporting_options(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_text("## Missing title\n", encoding="utf-8")
    result = run_cli(tmp_path, "validate", "bad.md")
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == "Validate failed: bad.md: expected a level-one title\n"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["bad.md"]


def test_validation_can_report_a_failure_in_both_formats(tmp_path: Path) -> None:
    path = tmp_path / "bad.md"
    path.write_text("## Missing title\n", encoding="utf-8")
    result = run_cli(tmp_path, "validate", path.name, "--annotate", "--summary", "summary.md")
    assert result.returncode == 1
    assert result.stderr == "Validate failed: bad.md: expected a level-one title\n"
    assert result.stdout == (
        "::error file=bad.md,title=Course content problem::bad.md: expected a level-one title\n"
    )
    assert (tmp_path / "summary.md").read_text(encoding="utf-8") == (
        "## The course was not published\n\nThe live site has not changed.\n\n"
        "```\nbad.md: expected a level-one title\n```\n\n"
        "See `EDITING.md`, under “When publishing fails”, for help correcting the file.\n\n"
    )


@pytest.fixture
def publishable_course(tmp_path: Path) -> Path:
    """Create a small course and team list at the normal publication paths."""
    source = tmp_path / "exercises"
    source.mkdir()
    (source / "module.md").write_text(
        "---\nid: module\ntitle: Module\n---\n\n# Module\n\n" + PUBLISHABLE_SECTION,
        encoding="utf-8",
    )
    (tmp_path / "people.yml").write_text(
        "coordinators: []\nresearch_team: []\ndata_platform: {name: Platform Editor}\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.parametrize("target", [(), ("exercises",)])
def test_course_validation_reports_a_broken_team_list(
    publishable_course: Path, target: tuple[str, ...],
) -> None:
    (publishable_course / "people.yml").write_text(
        "coordinators: []\nresearch_team: [{placeholder: true, name: Ana}]\n"
        "data_platform: {name: Platform Editor}\n",
        encoding="utf-8",
    )
    result = run_cli(
        publishable_course, "validate", *target, "--annotate", "--summary", "summary.md",
    )
    message = "people.yml, research_team[1]: a placeholder must contain only placeholder: true"
    assert result.returncode == 1
    assert result.stderr == f"Validate failed: {message}\n"
    assert result.stdout == f"::error file=people.yml,title=Course content problem::{message}\n"
    assert (publishable_course / "summary.md").read_text(encoding="utf-8") == (
        "## The course was not published\n\nThe live site has not changed.\n\n"
        f"```\n{message}\n```\n\n"
        "See `EDITING.md`, under “When publishing fails”, for help correcting the file.\n\n"
    )


def test_validation_summary_names_the_team_list_when_the_course_is_checked(
    publishable_course: Path,
) -> None:
    result = run_cli(publishable_course, "validate", "--annotate", "--summary", "summary.md")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "Modules: 1; subsections: 1; exercises: 1\nValidated: exercises\n"
    assert result.stderr == ""
    assert (publishable_course / "summary.md").read_text(encoding="utf-8") == (
        "Checked 1 module, 1 subsection and 1 exercise, and the team list.\n"
    )
