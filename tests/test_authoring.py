"""Execute both authoring guides and verify error catalogues and repository links."""

import ast
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from unicodedata import category
from urllib.parse import unquote, urlsplit

import pytest
from conftest import ROOT
from markdown_it import MarkdownIt
from markdown_it.token import Token

from agrarian_builder.parser import SourceError, discover_documents, parse_document
from agrarian_builder.policy import check_publication

AUTHORING_DOC = ROOT / "AUTHORING.md"
EDITING_DOC = ROOT / "EDITING.md"
DOCS = ("README.md", "EDITING.md", "AUTHORING.md", "DEVELOPMENT.md", "CONTRIBUTING.md")
CATALOGUE_HEADING = "10. Error catalogue"
NON_EXECUTABLE_FENCES = frozenset({"sh", "text", "yaml"})
EXERCISE_WRAPPER = """\
---
id: example
title: Example module
---

# Example module

## Example subsection

<!-- agrarian
id: example-subsection
-->

### Exercise 1

<!-- agrarian
id: exercise-1
-->

{body}"""


@dataclass(frozen=True)
class ExampleBlock:
    """One fenced executable example and its location in a guide."""

    document: str
    section: str
    line: int
    scope: str
    expectation: str
    expected_message: str | None
    body: str


def parse_fence_info(
    info: str, line: int, document: str = AUTHORING_DOC.name
) -> tuple[str, str, str | None] | None:
    """Parse a fenced-block info string, rejecting unrecognised forms."""
    stripped = info.strip()
    if stripped in NON_EXECUTABLE_FENCES:
        return None
    try:
        parts = shlex.split(stripped)
    except ValueError as error:
        raise ValueError(f"{document}:{line}: malformed fence info {info!r}: {error}") from error
    if len(parts) != 4 or parts[0] != "markdown" or parts[1] != "agrarian":
        raise ValueError(
            f"{document}:{line}: unrecognised fence info {info!r}; "
            "expected 'markdown agrarian <scope> <expectation>' or a plain code fence"
        )
    scope = parts[2]
    if scope not in {"module", "exercise"}:
        raise ValueError(
            f"{document}:{line}: unsupported example scope {scope!r} in {info!r}"
        )
    expectation = parts[3]
    if expectation == "valid":
        return scope, "valid", None
    if expectation.startswith("invalid="):
        substring = expectation.removeprefix("invalid=")
        if not substring:
            raise ValueError(
                f"{document}:{line}: invalid example requires a nonempty message substring"
            )
        return scope, "invalid", substring
    raise ValueError(
        f"{document}:{line}: unsupported example expectation {expectation!r} in {info!r}"
    )


def extract_examples(path: Path) -> list[ExampleBlock]:
    """Collect every executable ``markdown agrarian`` block from one guide."""
    markdown = MarkdownIt("commonmark").enable("table")
    tokens = markdown.parse(path.read_text(encoding="utf-8"))
    examples: list[ExampleBlock] = []
    current_section = ""
    for index, token in enumerate(tokens):
        if token.type == "heading_open" and token.tag == "h2":
            current_section = tokens[index + 1].content.strip()
        elif token.type == "fence":
            line = (token.map[0] + 1) if token.map else 0
            parsed = parse_fence_info(token.info, line, path.name)
            if parsed is None:
                continue
            scope, expectation, expected_message = parsed
            examples.append(
                ExampleBlock(
                    document=path.name,
                    section=current_section,
                    line=line,
                    scope=scope,
                    expectation=expectation,
                    expected_message=expected_message,
                    body=token.content,
                )
            )
    return examples


def extract_catalogue_templates(
    markdown_text: str,
    *,
    catalogue_heading: str = CATALOGUE_HEADING,
    expected_headers: tuple[str, ...] = ("Message template", "Cause", "Fix"),
) -> set[str]:
    """Extract every backticked message template from the Error catalogue table."""
    markdown = MarkdownIt("commonmark").enable("table")
    tokens = markdown.parse(markdown_text)
    in_catalogue = False
    in_tbody = False
    in_row = False
    column = -1
    templates: set[str] = set()
    headers: list[str] = []
    in_thead = False
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = tokens[index + 1].content.strip()
            if in_catalogue:
                break
            in_catalogue = heading == catalogue_heading
            continue
        if not in_catalogue:
            continue
        if token.type == "thead_open":
            in_thead = True
        elif token.type == "thead_close":
            in_thead = False
        elif in_thead and token.type == "inline":
            headers.append(token.content.strip())
        elif token.type == "tbody_open":
            in_tbody = True
        elif token.type == "tbody_close":
            in_tbody = False
        elif in_tbody and token.type == "tr_open":
            in_row = True
            column = -1
        elif in_tbody and token.type == "tr_close":
            in_row = False
        elif in_row and token.type == "td_open":
            column += 1
        elif in_row and column == 0 and token.type == "inline":
            code_tokens = [
                child.content for child in token.children or () if child.type == "code_inline"
            ]
            assert len(code_tokens) == 1, (
                f"Expected one backticked template in catalogue row, found {token.content!r}"
            )
            template = code_tokens[0]
            assert template not in templates, f"Duplicate error-catalogue template {template!r}"
            templates.add(template)
    assert tuple(headers) == expected_headers, headers
    return templates


def render_source_error_template(node: ast.AST, path: Path, line: int) -> str:
    """Render one ``SourceError(...)`` argument into its catalogue message template."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        rendered = node.value
    elif isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                parts.append("…")
            else:
                pytest.fail(f"{path}:{line}: unsupported f-string part {ast.dump(value)}")
        rendered = "".join(parts)
    else:
        pytest.fail(
            f"{path}:{line}: SourceError message is not an f-string or string literal: "
            f"{ast.dump(node)}"
        )
    return re.sub(r"^…(?:, …)*: ", "", rendered)


def collect_code_templates() -> set[str]:
    """Collect source diagnostic templates from the authoring and team checks."""
    templates: set[str] = set()
    for module in ("parser.py", "policy.py", "yaml_source.py", "people.py"):
        path = ROOT / "agrarian_builder" / module
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
                continue
            func = node.exc.func
            is_source_error = (isinstance(func, ast.Name) and func.id == "SourceError") or (
                isinstance(func, ast.Attribute) and func.attr == "SourceError"
            )
            if not is_source_error:
                continue
            if len(node.exc.args) != 1 or node.exc.keywords:
                pytest.fail(
                    f"{path}:{node.lineno}: expected one positional argument to SourceError"
                )
            templates.add(render_source_error_template(node.exc.args[0], path, node.lineno))
    return templates


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Read executable examples when pytest collects the example test."""
    if "example" in metafunc.fixturenames:
        examples = extract_examples(AUTHORING_DOC) + extract_examples(EDITING_DOC)
        ids = [f"{item.document}:{item.line}-{item.scope}-{item.expectation}" for item in examples]
        metafunc.parametrize("example", examples, ids=ids)


def test_authoring_examples_execute_against_parser_and_policy(
    example: ExampleBlock, tmp_path: Path
):
    source = (
        example.body
        if example.scope == "module"
        else EXERCISE_WRAPPER.format(body=example.body)
    )
    example_path = tmp_path / f"{example.document}-line-{example.line}.md"
    example_path.write_text(source, encoding="utf-8")
    if example.expectation == "valid":
        documents = discover_documents(example_path)
        check_publication(documents)
    else:
        assert example.expected_message is not None
        with pytest.raises(SourceError) as error:
            documents = discover_documents(example_path)
            check_publication(documents)
        assert example.expected_message in str(error.value)


def test_authoring_examples_cover_all_response_kinds_and_sections():
    response_kinds: set[str] = set()
    invalid_sections: set[str] = set()
    for example in extract_examples(AUTHORING_DOC):
        if example.expectation == "valid" and example.section.startswith("5."):
            source = (
                example.body
                if example.scope == "module"
                else EXERCISE_WRAPPER.format(body=example.body)
            )
            document = parse_document(source, source_path=f"{example.document}:{example.line}")
            for section in document.sections:
                for exercise in section.exercises:
                    response_kinds.update(question.kind for question in exercise.questions)
        elif example.expectation == "invalid":
            invalid_sections.add(example.section.split(".", 1)[0])
    assert response_kinds == {
        "single-choice",
        "multi-select",
        "inline-choice",
        "gap",
        "typed-gap",
        "matching",
    }
    assert {"2", "3", "4", "5", "6"} <= invalid_sections


@pytest.mark.parametrize(
    "bad_info",
    [
        "",
        "markdown",
        "markdown agrarian",
        "markdown agrarian bogus valid",
        "markdown agrarian exercise",
        "markdown agrarian exercise unknown",
        'markdown agrarian exercise invalid=""',
        "markdown agrarian exercise valid extra",
        "agrarian exercise valid",
        "python",
    ],
)
def test_unrecognised_fence_info_strings_are_rejected(bad_info: str):
    with pytest.raises(ValueError, match="AUTHORING.md:10:"):
        parse_fence_info(bad_info, 10)


def test_error_catalogue_matches_every_source_error_in_parser_and_policy():
    catalogue = extract_catalogue_templates(AUTHORING_DOC.read_text(encoding="utf-8"))
    code = collect_code_templates()
    missing = sorted(code - catalogue)
    stale = sorted(catalogue - code)
    assert not missing and not stale, f"missing={missing!r}, stale={stale!r}"


def test_non_literal_source_error_argument_fails_naming_line():
    call = ast.parse("raise SourceError(message)\n").body[0]
    assert isinstance(call, ast.Raise) and isinstance(call.exc, ast.Call)
    with pytest.raises(pytest.fail.Exception, match=r"sample\.py:42:.*not an f-string or string"):
        render_source_error_template(call.exc.args[0], Path("sample.py"), 42)



def test_editor_guide_gives_a_valid_example_for_each_response_kind() -> None:
    kinds: set[str] = set()
    for example in extract_examples(EDITING_DOC):
        if example.expectation == "valid":
            text = (
                example.body
                if example.scope == "module"
                else EXERCISE_WRAPPER.format(body=example.body)
            )
            document = parse_document(text, source_path=f"{example.document}:{example.line}")
            for section in document.sections:
                for exercise in section.exercises:
                    kinds.update(question.kind for question in exercise.questions)
    assert kinds == {
        "single-choice", "multi-select", "inline-choice", "gap", "typed-gap", "matching",
    }


def test_editor_errors_use_templates_from_the_authoring_catalogue() -> None:
    editor_errors = extract_catalogue_templates(
        EDITING_DOC.read_text(encoding="utf-8"),
        catalogue_heading="When publishing fails",
        expected_headers=("Message (as shown)", "What it means", "How to fix it"),
    )
    full_catalogue = extract_catalogue_templates(AUTHORING_DOC.read_text(encoding="utf-8"))
    assert editor_errors
    assert editor_errors <= full_catalogue, sorted(editor_errors - full_catalogue)


def _inline_text(tokens: list[Token]) -> str:
    return "".join(
        _inline_text(token.children)
        if token.children
        else token.content if token.type in {"text", "code_inline", "image"} else ""
        for token in tokens
    )


def _heading_anchors(tokens: list[Token]) -> set[str]:
    anchors: set[str] = set()
    for index, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        text = _inline_text(tokens[index + 1].children or []).strip().lower()
        base = "".join(
            "-" if character == " " else character
            for character in text
            if character in " -_" or character.isalnum() or category(character).startswith("M")
        )
        anchor = base
        suffix = 1
        while anchor in anchors:
            anchor = f"{base}-{suffix}"
            suffix += 1
        anchors.add(anchor)
    return anchors


def _relative_links(tokens: list[Token]) -> list[str]:
    links: list[str] = []
    for token in tokens:
        if token.children:
            links.extend(_relative_links(token.children))
        if token.type == "link_open" or token.type == "image":
            href = token.attrGet("href" if token.type == "link_open" else "src")
            if href:
                url = urlsplit(href)
                if not (url.scheme or url.netloc or url.path.startswith("/")):
                    links.append(href)
    return links


@pytest.mark.parametrize("filename", DOCS)
def test_documentation_relative_links_resolve_to_files_and_headings(filename: str) -> None:
    markdown = MarkdownIt("commonmark").enable("table")
    document = ROOT / filename
    tokens = markdown.parse(document.read_text(encoding="utf-8"))
    for href in _relative_links(tokens):
        url = urlsplit(href)
        target = document.parent / unquote(url.path) if url.path else document
        assert target.exists(), f"{filename}: {href} points to missing {target}"
        if url.fragment:
            assert target.is_file(), f"{filename}: {href} has no document for its heading"
            heading_tokens = markdown.parse(target.read_text(encoding="utf-8"))
            assert unquote(url.fragment) in _heading_anchors(heading_tokens), (
                f"{filename}: {href} points to a heading absent from {target.name}"
            )
