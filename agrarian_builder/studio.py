"""Package the course for the Authoring Studio, the browser page that checks edits.

The Studio runs this package's own checker and builder under Pyodide, so an
editor sees the messages Publish Pages would give before committing. This module
writes everything the page needs into one folder: the page files from
``studio/``, ``kit.zip`` with the course source, templates, static files and the
pure-Python files of the locked runtime libraries, and ``kit.json`` describing
the kit, the pinned Pyodide release and the error explanations from the editing
guides.

It deliberately does not build course pages, fetch anything from the network or
judge the course: the page runs the unmodified command line for that.
"""

import importlib.metadata
import io
import json
import re
import shutil
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, TypedDict

PROJECT_DISTRIBUTION = "agrarian-writing-builder"
KIT_FORMAT = 1
STUDIO_MARKER = ".agrarian-studio"
COURSE_FOLDERS = ("agrarian_builder", "templates", "static")
COMPILED_SUFFIXES = frozenset({".so", ".pyd", ".dylib", ".dll", ".pyc"})
GUIDE_HEADING = "### When publishing fails"
CATALOGUE_HEADING = "## 10. Error catalogue"
# A fixed timestamp keeps kit.zip byte-identical for identical inputs.
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)

_REQUIREMENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


class Explanation(TypedDict):
    """Plain-language help for one checker message template."""

    template: str
    means: str
    fix: str
    source: Literal["guide", "reference"]


@dataclass(frozen=True)
class StudioSummary:
    """What :func:`write_studio` produced."""

    output: Path
    kit_bytes: int
    course_files: int
    libraries: tuple[str, ...]
    pyodide: str


def runtime_distributions() -> list[str]:
    """Return the builder's runtime dependency closure, without optional extras.

    Returns
    -------
    list[str]
        Distribution names as their metadata spells them, sorted case-insensitively.
    """
    found: dict[str, str] = {}
    pending = [PROJECT_DISTRIBUTION]
    while pending:
        name = pending.pop()
        for requirement in importlib.metadata.requires(name) or []:
            if "extra ==" in requirement:
                continue
            match = _REQUIREMENT_NAME.match(requirement)
            if match is None:
                raise ValueError(f"{name}: cannot read requirement {requirement!r}")
            dependency = importlib.metadata.distribution(match.group()).metadata["Name"]
            if dependency.lower() not in found:
                found[dependency.lower()] = dependency
                pending.append(dependency)
    return sorted(found.values(), key=str.lower)


def pure_python_files(name: str) -> list[tuple[Path, PurePosixPath]]:
    """List a distribution's installed files that Pyodide can load as they are.

    Compiled extensions are left out. Every current runtime dependency treats its
    compiled speed-ups as optional and falls back to pure Python without them.

    Parameters
    ----------
    name
        Installed distribution name.

    Returns
    -------
    list[tuple[Path, PurePosixPath]]
        Installed file and its path relative to ``site-packages``, sorted by the latter.

    Raises
    ------
    ValueError
        The distribution provides no Python files to copy.
    """
    distribution = importlib.metadata.distribution(name)
    files: list[tuple[Path, PurePosixPath]] = []
    for file in distribution.files or []:
        top = file.parts[0]
        if top.endswith(".dist-info") or top == ".." or "__pycache__" in file.parts:
            continue
        if file.suffix in COMPILED_SUFFIXES:
            continue
        files.append((Path(str(distribution.locate_file(file))), PurePosixPath(*file.parts)))
    if not any(relative.suffix == ".py" for _, relative in files):
        raise ValueError(f"{name}: no Python files found to package for the Studio")
    return sorted(files, key=lambda item: item[1])


def _table_rows(text: str, heading: str, document: str) -> list[tuple[str, str, str]]:
    """Return the three-column body rows of the first table after a heading."""
    start = text.find(heading)
    if start < 0:
        raise ValueError(f"{document}: heading {heading!r} not found")
    rows: list[tuple[str, str, str]] = []
    in_table = False
    for line in text[start + len(heading):].splitlines():
        if not line.startswith("|"):
            if in_table:
                break
            continue
        in_table = True
        cells = [cell.strip().replace("\\|", "|") for cell in _UNESCAPED_PIPE.split(line)[1:-1]]
        if len(cells) != 3 or set(cells[0]) <= {"-", ":", " "}:
            continue
        rows.append((cells[0], cells[1], cells[2]))
    if len(rows) < 2:
        raise ValueError(f"{document}: no table found after {heading!r}")
    return rows[1:]  # the first row is the header


def error_explanations(editing: str, authoring: str) -> list[Explanation]:
    """Read the plain-language error table and the technical error catalogue.

    Parameters
    ----------
    editing
        Text of ``EDITING.md``; its "When publishing fails" table comes first.
    authoring
        Text of ``AUTHORING.md``; its error catalogue covers every other message.

    Returns
    -------
    list[Explanation]
        Guide rows, then catalogue rows, with the backticks removed from templates.
    """
    guide: list[Explanation] = [
        {"template": template.strip("`"), "means": means, "fix": fix, "source": "guide"}
        for template, means, fix in _table_rows(editing, GUIDE_HEADING, "EDITING.md")
    ]
    reference: list[Explanation] = [
        {"template": template.strip("`"), "means": cause, "fix": fix, "source": "reference"}
        for template, cause, fix in _table_rows(authoring, CATALOGUE_HEADING, "AUTHORING.md")
    ]
    return guide + reference


def _course_files(root: Path) -> list[tuple[Path, PurePosixPath]]:
    """List the course tree in the repository layout the builder expects."""
    files: list[tuple[Path, PurePosixPath]] = []
    for folder in COURSE_FOLDERS:
        for path in sorted((root / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                files.append((path, PurePosixPath(path.relative_to(root).as_posix())))
    for path in sorted((root / "exercises").rglob("*.md")):
        files.append((path, PurePosixPath(path.relative_to(root).as_posix())))
    files.append((root / "people.yml", PurePosixPath("people.yml")))
    return files


def _add(archive: zipfile.ZipFile, source: Path, name: str) -> None:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, source.read_bytes(), compresslevel=9)


def course_kit(root: Path) -> tuple[bytes, int, tuple[str, ...]]:
    """Pack the course tree and the locked runtime libraries into one zip.

    Parameters
    ----------
    root
        Repository root holding ``agrarian_builder/``, ``templates/``, ``static/``,
        ``exercises/`` and ``people.yml``.

    Returns
    -------
    tuple[bytes, int, tuple[str, ...]]
        The zip, the number of course files in it and the library names packed.
        Course files sit under ``course/`` and libraries under ``packages/``.
    """
    libraries = tuple(runtime_distributions())
    buffer = io.BytesIO()
    course = _course_files(root)
    with zipfile.ZipFile(buffer, "w") as archive:
        for source, relative in course:
            _add(archive, source, f"course/{relative}")
        for name in libraries:
            for source, relative in pure_python_files(name):
                _add(archive, source, f"packages/{relative}")
    return buffer.getvalue(), len(course), libraries


def pinned_pyodide(root: Path) -> str:
    """Return the Pyodide release pinned in ``package.json``.

    Parameters
    ----------
    root
        Repository root holding ``package.json``.

    Returns
    -------
    str
        Exact version, for example ``314.0.8``.

    Raises
    ------
    ValueError
        ``package.json`` does not pin an exact Pyodide version.
    """
    manifest = json.loads((root / "package.json").read_text(encoding="utf-8"))
    version = manifest.get("devDependencies", {}).get("pyodide")
    if not isinstance(version, str) or not re.fullmatch(r"\d+(\.\d+)*", version):
        raise ValueError("package.json: devDependencies must pin an exact pyodide version")
    return version


def _prepare_output(output: Path) -> None:
    """Clear an earlier Studio output, refusing to replace any other folder."""
    if output.exists():
        if (output / STUDIO_MARKER).is_file():
            shutil.rmtree(output)
        elif output.is_dir() and not any(output.iterdir()):
            output.rmdir()
        else:
            raise ValueError(f"{output}: not an Authoring Studio output; refusing to replace it")
    output.mkdir(parents=True)


def _editable_files(course: Iterable[PurePosixPath]) -> list[str]:
    paths = [str(path) for path in course]
    return [path for path in paths if path.startswith("exercises/")] + ["people.yml"]


def write_studio(output: Path, *, root: Path, revision: str | None = None) -> StudioSummary:
    """Write the Studio page, its course kit and the kit description.

    Parameters
    ----------
    output
        Folder to create, for example ``_site/studio``. An earlier Studio output
        there is replaced; any other existing content is refused.
    root
        Repository root to package.
    revision
        Optional commit identifier shown on the page.

    Returns
    -------
    StudioSummary
        Sizes and versions of what was written.
    """
    pyodide = pinned_pyodide(root)
    kit, course_count, libraries = course_kit(root)
    explanations = error_explanations(
        (root / "EDITING.md").read_text(encoding="utf-8"),
        (root / "AUTHORING.md").read_text(encoding="utf-8"),
    )
    page = root / "studio"
    if not (page / "index.html").is_file():
        raise ValueError(f"{page}: the Studio page files are missing")
    _prepare_output(output)
    for source in sorted(page.rglob("*")):
        if source.is_file():
            target = output / source.relative_to(page)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    (output / "kit.zip").write_bytes(kit)
    description = {
        "format": KIT_FORMAT,
        "pyodide": pyodide,
        "revision": revision,
        "libraries": {
            name: importlib.metadata.distribution(name).version for name in libraries
        },
        "editable": _editable_files(relative for _, relative in _course_files(root)),
        "explanations": explanations,
    }
    (output / "kit.json").write_text(
        json.dumps(description, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / STUDIO_MARKER).write_text("Written by agrarian studio.\n", encoding="utf-8")
    return StudioSummary(output, len(kit), course_count, libraries, pyodide)
