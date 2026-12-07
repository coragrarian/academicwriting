"""Format optional validation annotations and summaries for publication checks."""

import re
from pathlib import Path

from .parser import SourceError

_DATA_ESCAPES = str.maketrans({"%": "%25", "\r": "%0D", "\n": "%0A"})
_PROPERTY_ESCAPES = _DATA_ESCAPES | str.maketrans({":": "%3A", ",": "%2C"})


def annotation(source: Path, error: Exception) -> str:
    """Format a failure as a GitHub Actions error annotation.

    Parameters
    ----------
    source
        Validated Markdown file or directory.
    error
        Validation failure. A source diagnostic may start with a known file path.

    Returns
    -------
    str
        Escaped workflow command, including a file property when available.
    """
    message = str(error)
    if isinstance(error, SourceError):
        candidates = sorted(source.rglob("*.md")) if source.is_dir() else [source]
        known_paths = (str(path) for path in candidates if path.is_file())
        file = max(
            (path for path in known_paths if message.startswith(path)),
            key=len,
            default="",
        )
    else:
        file = ""
    properties = f"file={file.translate(_PROPERTY_ESCAPES)}," if file else ""
    return f"::error {properties}title=Course content problem::{message.translate(_DATA_ESCAPES)}"


def failure_summary(error: Exception) -> str:
    """Describe a validation failure, retaining the original diagnostic.

    Parameters
    ----------
    error
        Validation failure to quote in the editor's summary.

    Returns
    -------
    str
        Complete Markdown entry for the workflow run summary.
    """
    message = str(error)
    # A diagnostic may quote Markdown that itself contains a closing fence.
    longest_run = max((len(run) for run in re.findall(r"`+", message)), default=0)
    fence = "`" * max(3, longest_run + 1)
    return (
        "## The course was not published\n\n"
        "The live site has not changed.\n\n"
        f"{fence}\n{message}\n{fence}\n\n"
        "See `EDITING.md`, under “When publishing fails”, for help correcting the file.\n\n"
    )


def append_summary(path: Path, summary: str) -> None:
    """Append one validation result to a Markdown summary file.

    Parameters
    ----------
    path
        Markdown file to append to, including a workflow's per-step summary file.
    summary
        Complete entry, including its trailing newline.
    """
    with path.open("a", encoding="utf-8") as output:
        output.write(summary)
