"""Drive the Authoring Studio in Chromium on the frozen course.

The Studio is written by agrarian studio into a temporary site and served over
HTTP. Requests for Pyodide go to the release pinned in package-lock.json under
node_modules, so the tests read nothing from the network. Edits go through the
page's editor object, which studio.js exposes for these tests.
"""

import mimetypes
import shutil
import threading
from collections.abc import Iterator
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
from browser_support import QuietHandler
from conftest import ROOT, SNAPSHOT_COURSE
from playwright.sync_api import Page, Route, expect

from agrarian_builder.studio import pinned_pyodide, write_studio

pytestmark = [pytest.mark.browser, pytest.mark.snapshot]

PYODIDE_FILES = ROOT / "node_modules/pyodide"
TREE_FOLDERS = ("agrarian_builder", "templates", "static", "studio")
TREE_FILES = ("package.json", "EDITING.md", "AUTHORING.md")
EXERCISE_ONE = "- [x] b) To explain how the research"


@pytest.fixture(scope="module")
def studio_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Write the Studio for the frozen course and serve it on a loopback port."""
    if not (PYODIDE_FILES / "package.json").is_file():
        pytest.fail("the pinned Pyodide runtime is missing: run npm ci in the repository")
    base = tmp_path_factory.mktemp("studio")
    tree = base / "tree"
    for folder in TREE_FOLDERS:
        shutil.copytree(ROOT / folder, tree / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for name in TREE_FILES:
        shutil.copyfile(ROOT / name, tree / name)
    (tree / "exercises").mkdir()
    for module in sorted(SNAPSHOT_COURSE.glob("*.md")):
        shutil.copyfile(module, tree / "exercises" / module.name)
    shutil.copyfile(SNAPSHOT_COURSE / "people.yml", tree / "people.yml")
    site = base / "site"
    write_studio(site / "studio", root=tree, revision="0123456789abcdef")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(site)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/studio/"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def _serve_pyodide(route: Route) -> None:
    name = route.request.url.rsplit("/", 1)[-1].split("?", 1)[0]
    path = PYODIDE_FILES / name
    if not path.is_file():
        route.abort()
        return
    content_type = "application/wasm" if name.endswith(".wasm") else (
        mimetypes.guess_type(name)[0] or "application/octet-stream"
    )
    route.fulfill(path=path, content_type=content_type)


def _open(page: Page, url: str, file: str = "exercises/methods.md") -> None:
    version = pinned_pyodide(ROOT)
    page.route(f"https://cdn.jsdelivr.net/pyodide/v{version}/full/**", _serve_pyodide)
    page.goto(url)
    expect(page.locator("#loading")).to_be_hidden(timeout=90_000)
    expect(page.locator("#status")).to_have_class("ok", timeout=30_000)
    page.select_option("#file", file)


def _replace(page: Page, old: str, new: str) -> None:
    page.evaluate(
        """([old, replacement]) => {
          const view = window.agrarianStudio.view;
          const text = view.state.doc.toString();
          const at = text.indexOf(old);
          if (at < 0) throw new Error(`anchor not found: ${old}`);
          view.dispatch({
            changes: { from: at, to: at + old.length, insert: replacement }, userEvent: "input",
          });
        }""",
        [old, new],
    )


def _text(page: Page) -> str:
    return page.evaluate("() => window.agrarianStudio.view.state.doc.toString()")


def _rechecked(page: Page, status: str) -> None:
    # The Studio waits 450 ms after the last edit before checking.
    page.wait_for_timeout(900)
    expect(page.locator("#status")).to_have_class(status, timeout=30_000)


def _marked_lines(page: Page, kind: str) -> list[str]:
    return page.locator(f".cm-{kind}-line").all_text_contents()


def test_studio_starts_with_the_course_passing_its_checks(page: Page, studio_url: str) -> None:
    _open(page, studio_url)
    expect(page.locator("#status")).to_contain_text("No problems: this would publish.")
    expect(page.locator("#revision")).to_have_text("Course as published at 0123456.")
    expect(page.locator("#effects")).to_be_hidden()
    preview = page.frame_locator("#preview")
    expect(preview.locator("h1").first).to_be_visible()


def test_problem_shows_its_explanation_and_where_it_is(page: Page, studio_url: str) -> None:
    _open(page, studio_url)
    _replace(page, EXERCISE_ONE, "- [ ] b) To explain how the research")
    _rechecked(page, "bad")
    problem = page.locator("#problems li").first
    expect(problem).to_contain_text(
        "exercises/methods.md, Purpose of the Methods section, Exercise 1, exercise: "
        "choice list has no correct answer"
    )
    expect(problem).to_contain_text("What it means: All options are unchecked.")
    expect(problem).to_contain_text("How to fix it: Mark the correct option or options with [x].")
    problem.get_by_role("button", name="Show me where").click()
    marked = _marked_lines(page, "problem")
    assert marked[0] == "### Exercise 1"
    assert any(line.startswith("- [ ] b) To explain") for line in marked)
    expect(page.locator("#preview-note")).to_be_visible()


def test_saved_answer_panel_tells_cleared_from_rescored(page: Page, studio_url: str) -> None:
    _open(page, studio_url)
    _replace(
        page,
        "Choose the option that best summarises it.",
        "Choose the option that summarises it best.",
    )
    _rechecked(page, "ok")
    expect(page.locator("#effects")).to_be_hidden()

    _replace(
        page, "personal reflections on the importance", "personal reflections on the relevance"
    )
    _rechecked(page, "ok")
    effects = page.locator("#effects")
    expect(effects).to_contain_text("Your changes affect learners' saved answers in 1 exercise")
    expect(effects).to_contain_text(
        "The Methods section / Purpose of the Methods section / Exercise 1"
    )
    expect(effects).to_contain_text("Saved answers will be cleared on each learner's next visit")

    page.get_by_role("button", name="Undo my changes to this file").click()
    _rechecked(page, "ok")
    _replace(page, "- [ ] a) To present the researcher", "- [x] a) To present the researcher")
    _replace(page, EXERCISE_ONE, "- [ ] b) To explain how the research")
    _rechecked(page, "ok")
    expect(effects).to_contain_text("Your changes keep learners' saved answers")
    expect(effects).to_contain_text("Saved answers stay and will be checked again")


def test_published_ids_cannot_be_edited_but_an_exercise_can_be_removed(
    page: Page, studio_url: str
) -> None:
    _open(page, studio_url)
    before = _text(page)
    _replace(page, "id: exercise-1\n", "id: exercise-one\n")
    assert _text(page) == before
    expect(page.locator("#notice")).to_contain_text("they cannot be edited here")
    assert "id: purpose-of-the-methods-section" in _marked_lines(page, "locked")

    start = before.index("### Exercise 4\n")
    page.evaluate(
        """(start) => {
          const view = window.agrarianStudio.view;
          const end = view.state.doc.length;
          view.dispatch({ changes: { from: start, to: end }, userEvent: "delete" });
        }""",
        start,
    )
    assert "### Exercise 4" not in _text(page)
    _rechecked(page, "ok")
    expect(page.locator("#effects")).to_contain_text(
        "The Methods section / Grammar and vocabulary in the Methods section / Exercise 4"
    )
    expect(page.locator("#effects")).to_contain_text("Saved answers will be ignored")


def test_source_and_preview_follow_each_other(page: Page, studio_url: str) -> None:
    _open(page, studio_url)
    exercise = "/out/methods/purpose-of-the-methods-section/exercise-1/index.html"
    page.select_option("#page", exercise)
    preview = page.frame_locator("#preview")
    preview.locator("label", has_text="c) To interpret").first.click()
    expect(page.locator(".cm-linked-line")).to_have_text(
        "- [ ] c) To interpret the main findings and compare them with related studies "
        "reported in the literature."
    )

    page.evaluate(
        """() => {
          const view = window.agrarianStudio.view;
          const at = view.state.doc.toString().indexOf("- [ ] d) To summarise");
          view.focus();
          view.dispatch({ selection: { anchor: at + 8 }, userEvent: "select.pointer" });
        }"""
    )
    expect(preview.locator("[style*='outline']").first).to_contain_text("d) To summarise")

    preview.locator("a", has_text="Next").first.click()
    expect(page.locator("#page")).to_have_value(
        "/out/methods/purpose-of-the-methods-section/exercise-2/index.html"
    )
    expect(page.locator(".cm-linked-line")).to_have_text("### Exercise 2")
