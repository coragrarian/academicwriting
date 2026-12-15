"""Validate, inspect, build or preview the course, or write the Authoring Studio."""

import argparse
import difflib
import sys
from collections.abc import Sequence
from pathlib import Path

from jinja2 import TemplateError

from . import renderer
from .manifest import course_manifest, format_manifest
from .parser import SourceError, discover_documents
from .people import load_people
from .policy import check_publication
from .preview import serve_preview
from .renderer import build_site
from .studio import write_studio
from .validation_report import annotation, append_summary, failure_summary

COURSE_SOURCE = Path("exercises")
PEOPLE_PATH = Path("people.yml")
MANIFEST_PATH = Path("course.manifest.json")
DEFAULT_OUTPUT = Path("_site")
DEFAULT_STUDIO_OUTPUT = DEFAULT_OUTPUT / "studio"


def _preview_port(value: str) -> int:
    port = int(value)
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return port


def main(argv: Sequence[str] | None = None) -> int:
    """Run the repository CLI, retaining source context in failure diagnostics.

    Paths are relative to the working directory. Production builds and manifest
    write/check operations always read ``exercises/``; only ``validate`` and a
    read-only ``inspect`` accept a source file or another directory. Publication
    rules apply whenever the resolved source is ``exercises/``; any other file
    or directory is checked for grammar only.
    """
    parser = argparse.ArgumentParser(prog="agrarian", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate_command = commands.add_parser(
        "validate",
        help="Check course files and the team list without building the site.",
        description=(
            "Validate Markdown without generating site output. Publication rules and "
            "the team-list check apply to exercises/. A single file or any other directory "
            "is checked for grammar only."
        ),
    )
    validate_command.add_argument(
        "source",
        type=Path,
        nargs="?",
        default=COURSE_SOURCE,
        help=(
            "Markdown file or directory (default: exercises/; publication rules "
            "apply to exercises/, other sources are checked for grammar only)."
        ),
    )
    validate_command.add_argument(
        "--annotate",
        action="store_true",
        help="Report failures as GitHub Actions error annotations.",
    )
    validate_command.add_argument(
        "--summary",
        metavar="FILE",
        type=Path,
        help="Append the result to a Markdown summary.",
    )
    build_command = commands.add_parser(
        "build", help="Validate and rebuild the complete course from exercises/."
    )
    build_command.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Recognised build output directory (default: _site/).",
    )
    preview_command = commands.add_parser(
        "preview",
        help="Build and serve the complete course locally.",
        description=(
            "Build the complete course and serve it on 127.0.0.1. "
            "The generated 404 page links to the production site."
        ),
    )
    preview_command.add_argument(
        "--port", type=_preview_port, default=8000, help="Loopback port (default: 8000).",
    )
    preview_command.add_argument(
        "--no-open", action="store_true", help="Leave the browser closed.",
    )
    studio_command = commands.add_parser(
        "studio",
        help="Write the Authoring Studio and its course kit.",
        description=(
            "Write the Authoring Studio, a page that runs this course's own checker in "
            "the browser, with a kit of the course and its libraries from the working "
            "directory. It does not build or check the course."
        ),
    )
    studio_command.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_STUDIO_OUTPUT,
        help="Folder to write; an earlier Studio output is replaced (default: _site/studio/).",
    )
    studio_command.add_argument(
        "--revision", default=None, help="Commit identifier to show on the page.",
    )
    inspect_command = commands.add_parser(
        "inspect",
        help="Print, write or check the structural course manifest.",
        description=(
            "Print, write or check the structural course manifest. Publication rules "
            "apply when inspecting exercises/; a single file or any other directory "
            "is checked for grammar only."
        ),
    )
    inspect_command.add_argument(
        "source",
        type=Path,
        nargs="?",
        default=None,
        help=(
            "Markdown file or directory for stdout inspection (default: exercises/; "
            "publication rules apply to exercises/, other sources are checked for "
            "grammar only)."
        ),
    )
    mode = inspect_command.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help="Write course.manifest.json at the repository root from exercises/.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Check that course.manifest.json matches exercises/.",
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "studio":
        try:
            summary = write_studio(arguments.output, root=Path.cwd(), revision=arguments.revision)
        except (OSError, ValueError) as error:
            parser.exit(1, f"Studio failed: {error}\n")
        print(
            f"Studio: {summary.course_files} course files and {len(summary.libraries)} "
            f"libraries ({summary.kit_bytes / 1_000_000:.1f} MB); Pyodide {summary.pyodide}"
        )
        print(f"Output: {summary.output}")
        return 0
    if (
        arguments.command == "inspect"
        and (arguments.write or arguments.check)
        and arguments.source is not None
    ):
        parser.error("--write and --check always read exercises/; omit the source argument")

    if arguments.command == "validate":
        source = arguments.source
    elif arguments.command == "inspect":
        source = arguments.source or COURSE_SOURCE
    else:
        source = COURSE_SOURCE
    read_files: set[Path] = set()
    checked_team = False
    try:
        documents = discover_documents(source, read_files=read_files)
        if source.resolve() == COURSE_SOURCE.resolve():
            check_publication(documents)
            if arguments.command == "validate":
                # A SourceError from this loader diagnoses the file it has just read.
                read_files.add(PEOPLE_PATH)
                load_people(PEOPLE_PATH, renderer.STATIC)
                checked_team = True
        if arguments.command == "inspect":
            rendered = format_manifest(course_manifest(documents))
            if arguments.write:
                MANIFEST_PATH.write_text(rendered, encoding="utf-8")
                print(f"Wrote: {MANIFEST_PATH}")
                return 0
            if arguments.check:
                committed = MANIFEST_PATH.read_text(encoding="utf-8")
                if committed != rendered:
                    diff = "".join(
                        difflib.unified_diff(
                            committed.splitlines(keepends=True),
                            rendered.splitlines(keepends=True),
                            fromfile=str(MANIFEST_PATH),
                            tofile="exercises/",
                        )
                    )
                    if diff and not diff.endswith("\n"):
                        diff += "\n"
                    parser.exit(
                        1,
                        f"{diff}Course manifest is out of date: review the diff above, "
                        "then run agrarian inspect --write.\n",
                    )
                print("Manifest: up to date")
                return 0
            sys.stdout.write(rendered)
            return 0
        if arguments.command in {"build", "preview"}:
            output = DEFAULT_OUTPUT if arguments.command == "preview" else arguments.output
            people = load_people(PEOPLE_PATH, renderer.STATIC)
            build_site(documents, output, people=people)
            if arguments.command == "preview":
                serve_preview(output, arguments.port, open_browser=not arguments.no_open)
                return 0
    except (OSError, SourceError, ValueError, TemplateError) as error:
        if arguments.command == "validate":
            if arguments.annotate:
                print(annotation(read_files, error), flush=True)
            if arguments.summary is not None:
                try:
                    append_summary(arguments.summary, failure_summary(error))
                except OSError as summary_error:
                    print(f"Cannot write validation summary: {summary_error}", file=sys.stderr)
        parser.exit(1, f"{arguments.command.capitalize()} failed: {error}\n")

    sections = sum(len(document.sections) for document in documents)
    exercises = sum(
        len(section.exercises) for document in documents for section in document.sections
    )
    if arguments.command == "validate" and arguments.summary is not None:
        counts = ((len(documents), "module"), (sections, "subsection"), (exercises, "exercise"))
        labels = [f"{count} {unit if count == 1 else unit + 's'}" for count, unit in counts]
        team = ", and the team list" if checked_team else ""
        try:
            append_summary(
                arguments.summary, f"Checked {labels[0]}, {labels[1]} and {labels[2]}{team}.\n",
            )
        except OSError as error:
            parser.exit(1, f"Cannot write validation summary: {error}\n")
    print(f"Modules: {len(documents)}; subsections: {sections}; exercises: {exercises}")
    if arguments.command == "validate":
        print(f"Validated: {source}")
    else:
        learning_pages = len(documents) + sections + exercises
        print(f"Learning pages: {learning_pages}")
        print(
            f"Content pages: {learning_pages + 2}; HTML files including 404: {learning_pages + 3}"
        )
        print(f"Output: {arguments.output}")
    return 0
