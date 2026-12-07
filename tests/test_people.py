"""Exercise the public directory schema and its editor-facing diagnostics."""

from pathlib import Path

import pytest
import yaml

from agrarian_builder.parser import SourceError
from agrarian_builder.people import People, Person, load_people


def _write_people(path: Path, **overrides: object) -> None:
    contents: dict[str, object] = {
        "coordinators": [{"name": "First Editor"}, {"name": "Second Editor"}],
        "research_team": [{"placeholder": True}],
        "data_platform": {"name": "Platform Editor"},
    }
    contents.update(overrides)
    path.write_text(yaml.safe_dump(contents), encoding="utf-8")


def test_people_preserves_authored_order_and_optional_public_fields(tmp_path: Path) -> None:
    people = tmp_path / "people.yml"
    static = tmp_path / "assets"
    portrait = static / "people/editor.jpg"
    portrait.parent.mkdir(parents=True)
    portrait.touch()
    member = {
        "name": "Named Researcher",
        "role": "Researcher",
        "affiliation": "University",
        "contribution": "Writes exercises",
        "portrait": "people/editor.jpg",
        "profile_url": "https://example.org/researcher",
    }
    _write_people(people, research_team=[{"placeholder": True}, member])
    assert load_people(people, static) == People(
        (Person(name="First Editor"), Person(name="Second Editor")),
        (Person(placeholder=True), Person(**member)),
        Person(name="Platform Editor"),
    )


@pytest.mark.parametrize(
    ("group", "value", "location", "message"),
    (
        ("coordinators", "wrong", "coordinators", "expected a list of people"),
        (
            "coordinators", [{"name": "First Editor"}, "wrong"],
            "coordinators[2]", "expected a mapping for a person",
        ),
        ("research_team", {}, "research_team", "expected a list of people"),
        ("data_platform", [], "data_platform", "expected a mapping for a person"),
        (
            "research_team", [{"name": "Member", "job": "Writer"}], "research_team[1]",
            "unknown field 'job'",
        ),
        ("data_platform", {"name": True}, "data_platform", "name must be text"),
        (
            "research_team", [{"placeholder": 1}], "research_team[1]",
            "placeholder must be true or false",
        ),
        (
            "research_team", [{"placeholder": True, "name": "Member"}], "research_team[1]",
            "a placeholder must contain only placeholder: true",
        ),
        ("data_platform", {"role": "Editor"}, "data_platform", "a named entry requires name"),
        ("data_platform", {"name": " "}, "data_platform", "a named entry requires name"),
        (
            "data_platform", {"name": "Editor", "portrait": "/outside.jpg"},
            "data_platform", "portrait must be a relative path inside static/",
        ),
        (
            "data_platform", {"name": "Editor", "portrait": "C:/outside.jpg"},
            "data_platform", "portrait must be a relative path inside static/",
        ),
        (
            "data_platform", {"name": "Editor", "portrait": "people/../outside.jpg"},
            "data_platform", "portrait must not contain '..'",
        ),
        (
            "data_platform", {"name": "Editor", "portrait": "people/missing.jpg"},
            "data_platform", "portrait 'people/missing.jpg' must be a file inside static/",
        ),
        (
            "data_platform", {"name": "Editor", "profile_url": "http://example.org"},
            "data_platform", "profile_url must start with https://",
        ),
        ("partners", [], "partners", "unknown group"),
    ),
)
def test_invalid_people_entries_name_the_file_and_entry(
    tmp_path: Path, group: str, value: object, location: str, message: str,
) -> None:
    path = tmp_path / "people.yml"
    _write_people(path, **{group: value})
    with pytest.raises(SourceError) as error:
        load_people(path, tmp_path / "static")
    assert str(error.value) == f"{path}, {location}: {message}"


def test_people_reports_a_missing_group_by_name(tmp_path: Path) -> None:
    path = tmp_path / "people.yml"
    path.write_text("coordinators: []\ndata_platform: {name: Editor}\n", encoding="utf-8")
    with pytest.raises(SourceError) as error:
        load_people(path, tmp_path / "static")
    assert str(error.value) == f"{path}, research_team: missing group"


@pytest.mark.parametrize(
    ("entry", "message"),
    (
        ("{name: First, name: Second}", "duplicate YAML key 'name'"),
        ("!unsafe {name: First}", "could not determine a constructor for the tag '!unsafe'"),
    ),
)
def test_people_rejects_duplicate_keys_and_unsafe_yaml_tags(
    tmp_path: Path, entry: str, message: str,
) -> None:
    path = tmp_path / "people.yml"
    path.write_text(
        f"coordinators: []\nresearch_team: []\ndata_platform: {entry}\n",
        encoding="utf-8",
    )
    with pytest.raises(SourceError) as error:
        load_people(path, tmp_path / "static")
    assert str(error.value).startswith(f"{path}: malformed YAML: {message}")
    assert "line 3" in str(error.value)
