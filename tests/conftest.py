"""Provide separate inputs for compiler regressions and live course checks.

The four modules in tests/fixtures/snapshot form a frozen compiler fixture.
The team-list copy is frozen as well. These fixtures stay fixed as editors publish.
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from browser_support import serve_site
from playwright.sync_api import sync_playwright

from agrarian_builder.model import Document
from agrarian_builder.parser import discover_documents
from agrarian_builder.people import People, load_people

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_COURSE = ROOT / "tests/fixtures/course"
SNAPSHOT_COURSE = ROOT / "tests/fixtures/snapshot"
LIVE_COURSE = ROOT / "exercises"
SNAPSHOT_FIXTURES = frozenset(
    {"documents", "introduction", "methods", "results", "discussion", "site", "snapshot_people"}
)
LIVE_FIXTURES = frozenset({"live_documents", "live_site", "live_people"})


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Raise a collection error when a test uses content outside its marker contract."""
    for item in items:
        if not isinstance(item, pytest.Function):
            continue
        fixtures = set(item.fixturenames)
        callspec = getattr(item, "callspec", None)
        live_parameter = (
            callspec is not None and callspec.params.get("course_inputs") == LIVE_COURSE
        )
        uses_live = bool(fixtures & LIVE_FIXTURES) or live_parameter
        uses_snapshot = bool(fixtures & SNAPSHOT_FIXTURES)
        if uses_live and uses_snapshot:
            raise pytest.UsageError(f"{item.nodeid}: mixes live course and snapshot fixtures")
        live_marker = item.get_closest_marker("course") or item.get_closest_marker("manifest")
        if uses_live and not live_marker:
            raise pytest.UsageError(
                f"{item.nodeid}: live course requires the course or manifest marker"
            )
        if uses_snapshot and not item.get_closest_marker("snapshot"):
            raise pytest.UsageError(f"{item.nodeid}: snapshot fixtures require the snapshot marker")


@pytest.fixture(scope="session")
def documents() -> list[Document]:
    return discover_documents(SNAPSHOT_COURSE)


@pytest.fixture(scope="session")
def live_documents() -> list[Document]:
    return discover_documents(LIVE_COURSE)


@pytest.fixture(scope="session")
def introduction(documents):
    return next(document for document in documents if document.slug == "introduction")


@pytest.fixture(scope="session")
def methods(documents):
    return next(document for document in documents if document.slug == "methods")


@pytest.fixture(scope="session")
def results(documents):
    return next(document for document in documents if document.slug == "results")


@pytest.fixture(scope="session")
def discussion(documents):
    return next(document for document in documents if document.slug == "discussion")


@pytest.fixture(scope="session")
def synthetic_documents():
    return discover_documents(SYNTHETIC_COURSE)


@pytest.fixture(params=[
    pytest.param(SYNTHETIC_COURSE, id="synthetic"),
    pytest.param(LIVE_COURSE, id="live", marks=pytest.mark.course),
])
def course_inputs(request: pytest.FixtureRequest) -> tuple[list[Document], People]:
    """Pair the documents and team list from the same source category."""
    source: Path = request.param
    people_fixture = "live_people" if source == LIVE_COURSE else "synthetic_people"
    return discover_documents(source), cast(People, request.getfixturevalue(people_fixture))


@pytest.fixture(scope="session")
def synthetic_people() -> People:
    return load_people(SYNTHETIC_COURSE / "people.yml", ROOT / "static")


@pytest.fixture(scope="session")
def snapshot_people() -> People:
    return load_people(SNAPSHOT_COURSE / "people.yml", ROOT / "static")


@pytest.fixture(scope="session")
def live_people() -> People:
    return load_people(ROOT / "people.yml", ROOT / "static")


@pytest.fixture(scope="session")
def site(
    tmp_path_factory: pytest.TempPathFactory, documents: list[Document], snapshot_people: People,
) -> Iterator[tuple[str, Path]]:
    root = tmp_path_factory.mktemp("snapshot-browser")
    with serve_site(documents, root, people=snapshot_people) as served:
        yield served


@pytest.fixture(scope="session")
def live_site(
    tmp_path_factory: pytest.TempPathFactory, live_documents: list[Document], live_people: People,
) -> Iterator[tuple[str, Path]]:
    root = tmp_path_factory.mktemp("live-browser")
    with serve_site(live_documents, root, people=live_people) as served:
        yield served


@pytest.fixture(scope="session")
def synthetic_site(
    tmp_path_factory: pytest.TempPathFactory,
    synthetic_documents: list[Document],
    synthetic_people: People,
) -> Iterator[tuple[str, Path]]:
    root = tmp_path_factory.mktemp("synthetic-browser")
    with serve_site(synthetic_documents, root, people=synthetic_people) as served:
        yield served


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=os.environ.get("AGRARIAN_BROWSER_CHANNEL") or None
        )
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    """Isolate saved state and surface uncaught runtime errors in every page."""
    context = browser.new_context(
        viewport={"width": 1280, "height": 900}, reduced_motion="reduce"
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    try:
        assert not errors, errors
    finally:
        context.close()
