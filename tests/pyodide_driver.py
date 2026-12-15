"""Run builder commands on a course tree and report their observable output.

The same file runs under CPython and under Pyodide, so a comparison of the two
reports isolates the interpreter. For each run it applies the listed text edits,
calls the command-line entry point in the same process, restores the edited
files and records the exit code, both output streams, the text of any requested
files and SHA-256 hashes of every file in a requested output folder.

It deliberately does not judge the results; the test that calls it does. It
imports nothing from pytest so that it can run inside Pyodide unchanged.
"""

import contextlib
import hashlib
import io
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict


class Edit(TypedDict):
    """One exact text replacement in a file under the course tree."""

    path: str
    old: str
    new: str


class RunSpec(TypedDict):
    """One command to run and what to record about it."""

    name: str
    argv: list[str]
    edits: list[Edit]
    read: list[str]
    hash_folder: str | None


class RunReport(TypedDict):
    """Everything observable about one command."""

    name: str
    code: int
    stdout: str
    stderr: str
    files: dict[str, str]
    hashes: dict[str, str]


def _apply_edit(root: Path, edit: Edit) -> str:
    """Replace one unique anchor and return the original text for restoring."""
    path = root / edit["path"]
    original = path.read_text(encoding="utf-8")
    count = original.count(edit["old"])
    if count != 1:
        raise ValueError(f"{edit['path']}: edit anchor occurs {count} times, expected once")
    path.write_text(original.replace(edit["old"], edit["new"], 1), encoding="utf-8")
    return original


def _hash_folder(folder: Path) -> dict[str, str]:
    """Hash every file below a folder, keyed by its POSIX path relative to it."""
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def run_all(root: Path, runs: Sequence[RunSpec]) -> list[RunReport]:
    """Run each command from the course tree root and report what it produced.

    Parameters
    ----------
    root
        Folder laid out like the repository: ``agrarian_builder/``,
        ``exercises/``, ``people.yml``, ``static/`` and ``templates/``.
    runs
        Commands in order. Edits are restored before the next run starts.

    Returns
    -------
    list[RunReport]
        One report per run, in the same order.
    """
    os.chdir(root)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from agrarian_builder import cli

    reports: list[RunReport] = []
    for run in runs:
        originals = {edit["path"]: _apply_edit(root, edit) for edit in run["edits"]}
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    code = cli.main(run["argv"])
                except SystemExit as exit_request:
                    code = exit_request.code if isinstance(exit_request.code, int) else 1
        finally:
            for relative, text in originals.items():
                (root / relative).write_text(text, encoding="utf-8")
        folder = run["hash_folder"]
        reports.append(
            {
                "name": run["name"],
                "code": code,
                "stdout": stdout.getvalue(),
                "stderr": stderr.getvalue(),
                "files": {
                    relative: (root / relative).read_text(encoding="utf-8")
                    for relative in run["read"]
                },
                "hashes": _hash_folder(root / folder) if folder is not None else {},
            }
        )
    return reports


def main(argv: Sequence[str]) -> int:
    """Run the commands in a JSON specification and write the reports as JSON.

    Parameters
    ----------
    argv
        Course tree root, specification file and report file, in that order.

    Returns
    -------
    int
        Zero once the report has been written.
    """
    # Resolve before run_all changes the working directory to the course tree.
    root, spec, report = (Path(value).resolve() for value in argv)
    runs: list[RunSpec] = json.loads(spec.read_text(encoding="utf-8"))
    reports = run_all(root, runs)
    report.write_text(json.dumps(reports, indent=2, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
