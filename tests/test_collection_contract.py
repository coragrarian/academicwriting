"""Exercise rejection through pytest's actual collection path."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT


@pytest.mark.parametrize(
    ("declaration", "fixtures", "node_suffix", "message"),
    (
        ("", "live_documents", "", "live course requires the course or manifest marker"),
        ("", "live_site", "", "live course requires the course or manifest marker"),
        (
            (
                '@pytest.mark.parametrize("course_inputs", [LIVE_COURSE], indirect=True, '
                'ids=["live"])'
            ),
            "course_inputs",
            "[live]",
            "live course requires the course or manifest marker",
        ),
        ("", "introduction", "", "snapshot fixtures require the snapshot marker"),
        ("", "snapshot_people", "", "snapshot fixtures require the snapshot marker"),
        ("", "live_people", "", "live course requires the course or manifest marker"),
        (
            "@pytest.mark.course\n@pytest.mark.snapshot",
            "live_site, site",
            "",
            "mixes live course and snapshot fixtures",
        ),
    ),
)
def test_collection_rejects_data_access_outside_its_marker(
    tmp_path: Path, declaration: str, fixtures: str, node_suffix: str, message: str
) -> None:
    for filename in ("conftest.py", "browser_support.py"):
        shutil.copyfile(ROOT / "tests" / filename, tmp_path / filename)
    (tmp_path / "test_probe.py").write_text(
        f"import pytest\nfrom conftest import LIVE_COURSE\n\n{declaration}\n"
        f"def test_probe({fixtures}):\n    pass\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-c", str(ROOT / "pyproject.toml"),
            f"--rootdir={tmp_path}", "--collect-only", "-q",
            "-p", "no:cacheprovider", "test_probe.py",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, result.stdout + result.stderr
    assert f"test_probe.py::test_probe{node_suffix}: {message}" in result.stderr
