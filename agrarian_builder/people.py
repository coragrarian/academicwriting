"""Load and validate the public project directory independently of course content."""

from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .yaml_source import SourceError, yaml_mapping

_TEXT_FIELDS = ("name", "role", "affiliation", "contribution", "portrait", "profile_url")
_ENTRY_FIELDS = frozenset((*_TEXT_FIELDS, "placeholder"))
_GROUPS = ("coordinators", "research_team", "data_platform")


@dataclass(frozen=True)
class Person:
    """A directory entry with portrait paths relative to the static directory."""

    name: str | None = None
    role: str | None = None
    affiliation: str | None = None
    contribution: str | None = None
    portrait: str | None = None
    profile_url: str | None = None
    placeholder: bool = False

    @property
    def initials(self) -> str:
        """Derive decorative initials when a public name exists."""
        return "".join(word[0] for word in self.name.split()) if self.name else ""


@dataclass(frozen=True)
class People:
    """Public team entries in the order used on the About page."""

    coordinators: tuple[Person, ...]
    research_team: tuple[Person, ...]
    data_platform: Person


def _person(entry: object, context: str, static: Path) -> Person:
    if not isinstance(entry, dict):
        raise SourceError(f"{context}: expected a mapping for a person")
    for field in entry:
        if field not in _ENTRY_FIELDS:
            raise SourceError(f"{context}: unknown field {field!r}")

    placeholder = entry.get("placeholder", False)
    if not isinstance(placeholder, bool):
        raise SourceError(f"{context}: placeholder must be true or false")
    if placeholder:
        if len(entry) > 1:
            raise SourceError(f"{context}: a placeholder must contain only placeholder: true")
        return Person(placeholder=True)

    values: dict[str, str] = {}
    for field in _TEXT_FIELDS:
        if field not in entry:
            continue
        value = entry[field]
        if not isinstance(value, str):
            raise SourceError(f"{context}: {field} must be text")
        values[field] = value
    name = values.get("name")
    if not name or not name.strip():
        raise SourceError(f"{context}: a named entry requires name")

    portrait = values.get("portrait")
    if portrait is not None:
        route = Path(portrait)
        windows_route = PureWindowsPath(portrait)
        if route.is_absolute() or windows_route.drive or windows_route.root:
            raise SourceError(f"{context}: portrait must be a relative path inside static/")
        if ".." in route.parts or ".." in windows_route.parts:
            raise SourceError(f"{context}: portrait must not contain '..'")
        asset = (static / route).resolve()
        if not asset.is_relative_to(static) or not asset.is_file():
            raise SourceError(f"{context}: portrait {portrait!r} must be a file inside static/")

    profile_url = values.get("profile_url")
    if profile_url is not None and not profile_url.startswith("https://"):
        raise SourceError(f"{context}: profile_url must start with https://")
    return Person(
        name=name,
        role=values.get("role"),
        affiliation=values.get("affiliation"),
        contribution=values.get("contribution"),
        portrait=portrait,
        profile_url=profile_url,
    )


def _people_group(entries: object, context: str, static: Path) -> tuple[Person, ...]:
    if not isinstance(entries, list):
        raise SourceError(f"{context}: expected a list of people")
    return tuple(
        _person(entry, f"{context}[{index}]", static)
        for index, entry in enumerate(entries, start=1)
    )


def load_people(path: Path, static: Path) -> People:
    """Read the team's YAML file, rejecting ambiguous or invalid entries.

    Parameters
    ----------
    path
        Path to the directory file, as it should appear in diagnostics.
    static
        Directory containing the assets the renderer will copy.

    Returns
    -------
    People
        Immutable directory, with listed groups in their authored order.

    Raises
    ------
    SourceError
        The file has malformed YAML or an entry violates the directory schema.
    OSError
        The directory file cannot be read.
    """
    entries = yaml_mapping(path.read_text(encoding="utf-8"), str(path))
    for group in entries:
        if group not in _GROUPS:
            raise SourceError(f"{path}, {group}: unknown group")
    for group in _GROUPS:
        if group not in entries:
            raise SourceError(f"{path}, {group}: missing group")
    static = static.resolve()
    return People(
        coordinators=_people_group(entries["coordinators"], f"{path}, coordinators", static),
        research_team=_people_group(entries["research_team"], f"{path}, research_team", static),
        data_platform=_person(entries["data_platform"], f"{path}, data_platform", static),
    )
