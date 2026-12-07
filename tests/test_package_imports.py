"""Enforce the public import boundaries of the builder package."""

import ast
from pathlib import Path

import pytest
from conftest import ROOT


def _private_imports(path: Path, source: str) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if not isinstance(node, ast.ImportFrom):
            continue
        if not node.level and (node.module or "").split(".")[0] != "agrarian_builder":
            continue
        for imported in node.names:
            if imported.name.startswith("_"):
                findings.append(f"{path}:{node.lineno}: imports private name {imported.name!r}")
    return findings


def test_builder_modules_import_only_public_package_names() -> None:
    findings = [
        finding
        for path in sorted((ROOT / "agrarian_builder").rglob("*.py"))
        for finding in _private_imports(path.relative_to(ROOT), path.read_text(encoding="utf-8"))
    ]
    assert not findings, "\n".join(findings)


@pytest.mark.parametrize("module", [".parser", "agrarian_builder.parser"])
def test_private_builder_import_is_reported_with_its_location(module: str) -> None:
    path = Path("agrarian_builder/example.py")
    source = f"import ast\nfrom {module} import _helper as helper, SourceError\n"
    assert _private_imports(path, source) == [
        "agrarian_builder/example.py:2: imports private name '_helper'",
    ]
