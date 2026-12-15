"""Prove the committed Studio editor bundle was built from package-lock.json.

tools/build_studio_editor.mjs --check rebuilds studio/vendor/codemirror.js and its
licence file in memory from node_modules and fails if either differs from the
committed copy. It needs Node.js and npm ci, like the Pyodide comparison.
"""

import shutil
import subprocess

import pytest
from conftest import ROOT

pytestmark = pytest.mark.vendored


def test_committed_studio_editor_matches_the_locked_packages() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required: install it and run npm ci")
    if not (ROOT / "node_modules/esbuild/package.json").is_file():
        pytest.fail("the pinned build tools are missing: run npm ci in the repository")
    result = subprocess.run(
        [node, "tools/build_studio_editor.mjs", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Studio editor up to date:")
