"""Verify the complete site, portable links, semantic markup and output safety."""

import json
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, replace
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from conftest import ROOT, SNAPSHOT_COURSE
from site_support import (
    PRODUCTION_URL,
    Page,
    course_sequence,
    local_link_target,
    navigation_targets,
)

from agrarian_builder import renderer
from agrarian_builder.contracts import (
    AnswerPayload,
    CourseSiteData,
    FeedbackPayload,
    GroupPayload,
    HomeSiteData,
    QuestionPayload,
)
from agrarian_builder.model import Document
from agrarian_builder.parser import parse_document
from agrarian_builder.people import People
from agrarian_builder.renderer import build_site


def test_complete_build(tmp_path, course_inputs):
    documents, people = course_inputs
    exercises = [entry for doc in documents for section in doc.sections for entry in section.exercises]
    output = tmp_path / "study"
    sources = {
        Path(doc.source_path): sha256(Path(doc.source_path).read_bytes()).hexdigest()
        for doc in documents
    }
    build_site(documents, output, people=people)
    pages = {path: Page(path.read_text()) for path in output.rglob("*.html")}
    assert len(pages) == len(course_sequence(documents)) + 3
    assert len([page for page in pages.values() if "answer-key" in page.scripts]) == len(exercises)
    home = (output / "index.html").read_text()
    assert [attrs["href"] for _, attrs in Page(home).elements if attrs.get("class") == "contents-link"] == [
        f"{doc.slug}/index.html" for doc in documents
    ]
    assert json.loads(pages[output / "index.html"].scripts["site-data"]) == {
        "modules": {
            doc.slug: [entry.id for section in doc.sections for entry in section.exercises]
            for doc in documents
        },
        "exercise_urls": {
            exercise.id: f"{doc.slug}/{section.slug}/{exercise.slug}/index.html"
            for doc in documents
            for section in doc.sections
            for exercise in section.exercises
        },
    }
    for path, page in pages.items():
        source = path.read_text()
        assert 'CorAgrarian <span class="site-name-course">Academic Writing</span>' in source.split("</header>", 1)[0]
        not_found = path.relative_to(output) == Path("404.html")
        public_page = path.relative_to(output) in {
            Path("index.html"), Path("about/index.html"), Path("404.html"),
        }
        assert source.count("data-site-navigation") == (0 if public_page else 1)
        assert source.count("data-page-content") == 1
        assert "<!-- agrarian" not in source
        assert 'class="correct-answer"' not in source
        header_links = [attrs for tag, attrs in page.regions["header"] if tag == "a"]
        assert [attrs.get("class") for attrs in header_links] == [
            "site-name", "course-link", "about-link",
        ]
        assert next(attrs for tag, attrs in page.regions["header"] if tag == "header")["class"] == "site-header"
        relative_path = path.relative_to(output)
        assert header_links[0].get("aria-current") == (
            "page" if relative_path == Path("index.html") else None
        )
        assert header_links[1].get("aria-current") == (None if public_page else "true")
        assert header_links[2].get("aria-current") == (
            "page" if relative_path == Path("about/index.html") else None
        )
        about_links = [
            attrs for tag, attrs in page.elements
            if tag == "a" and attrs.get("class") == "about-link"
        ]
        assert len(about_links) == 1
        assert local_link_target(output, path, about_links[0]["href"]) == output / "about/index.html"
        nav_nodes = {
            attrs["data-nav-node"]: attrs
            for _, attrs in page.elements
            if "data-nav-node" in attrs
        }
        if public_page:
            assert not nav_nodes
            assert not any("data-exercise-link" in attrs for _, attrs in page.elements)
        else:
            assert len(nav_nodes) == len(documents) + sum(len(doc.sections) for doc in documents)
            for document in documents:
                assert f"module:{document.slug}" in nav_nodes
                for section in document.sections:
                    assert f"section:{document.slug}:{section.slug}" in nav_nodes
            assert sum(
                1 for _, attrs in page.elements if "data-exercise-link" in attrs
            ) >= len(exercises)
        current_links = [
            attrs for tag, attrs in page.elements
            if tag == "a" and attrs.get("aria-current") == "page"
        ]
        assert len(current_links) == (0 if not_found else 1)
        assert all(local_link_target(output, path, attrs["href"]) == path for attrs in current_links)
        has_current_crumb = "answer-key" not in page.scripts and relative_path not in {
            Path("index.html"), Path("404.html"),
        }
        assert sum(
            1 for tag, attrs in page.elements if tag == "li" and attrs.get("aria-current") == "page"
        ) == int(has_current_crumb)
        data = {}
        if public_page and path.relative_to(output) != Path("index.html"):
            assert "site-data" not in page.scripts
            assert not any(tag == "script" for tag, _ in page.elements)
        elif not public_page:
            data = json.loads(page.scripts["site-data"])
            assert data["course_sections"] == {
                document.slug: {
                    section.slug: [exercise.id for exercise in section.exercises]
                    for section in document.sections
                }
                for document in documents
            }
            assert page.title.endswith(" · Academic Writing for Agrarian Sciences | CorAgrarian")
        for node_id, attrs in nav_nodes.items():
            assert ("open" in attrs) == ("data-nav-current" in attrs)
            if node_id.startswith("module:"):
                assert ("open" in attrs) == (node_id == f"module:{data['module']}")
        assets = ("styles.css",)
        if path.relative_to(output) == Path("index.html"):
            assets += ("progress.js", "home.js")
        elif not public_page:
            assets += ("progress.js", "exercises.js", "navigation.js")
        for asset in assets:
            assert any(link.endswith("assets/" + asset) for link in page.links)
    ids = set()
    for document in documents:
        assert (output / document.slug / "index.html").is_file()
        for section in document.sections:
            overview = pages[output / document.slug / section.slug / "index.html"]
            exercise_links = [
                attrs for tag, attrs in overview.regions["main"]
                if tag == "a" and "data-exercise-link" in attrs
            ]
            assert [
                (link["data-exercise-link"], link["data-module-id"], link["href"])
                for link in exercise_links
            ] == [
                (exercise.id, document.slug, f"{exercise.slug}/index.html")
                for exercise in section.exercises
            ]
            assert any(
                attrs.get("aria-current") == "page" and attrs.get("href") == "index.html"
                for _, attrs in overview.elements
            )
            for position, exercise in enumerate(section.exercises, 1):
                path = output / document.slug / section.slug / exercise.slug / "index.html"
                page = pages[path]
                source = path.read_text()
                heading = source.split('<div class="page-head exercise-head">', 1)[1].split(
                    '<form id="exercise-form"', 1
                )[0]
                if len(section.exercises) > 1:
                    assert (
                        f'<p class="exercise-position">Exercise {position} of '
                        f'{len(section.exercises)} in this subsection</p>'
                        in heading
                    )
                else:
                    assert 'class="exercise-position"' not in heading
                assert exercise.id not in ids
                ids.add(exercise.id)
                data = json.loads(page.scripts["site-data"])
                assert data["module"] == document.slug
                assert data["sections"][section.slug] == [entry.id for entry in section.exercises]
                assert data["modules"][document.slug] == [
                    entry.id for subsection in document.sections for entry in subsection.exercises
                ]
                answers = json.loads(page.scripts["answer-key"])
                assert set(answers["questions"]) == {
                    question.id for question in exercise.questions
                }
                assert sum(len(group["questions"]) for group in answers["groups"]) == len(
                    exercise.questions
                )
                assert (
                    sum(
                        1
                        for tag, attrs in page.elements
                        if tag == "button" and attrs.get("type") == "submit"
                    )
                    == 1
                )
                assert sum(1 for _, attrs in page.elements if "data-question" in attrs) == len(
                    exercise.questions
                )
                assert sum(
                    1 for _, attrs in page.elements if attrs.get("class") == "exercise-item"
                ) == len(exercise.items)
                for question in exercise.questions:
                    assert question.id + "-feedback" in page.ids
                    assert answers["questions"][question.id]["expected"] == (
                        question.answer if question.kind == "typed-gap" else question.correct_indices
                    )
                for question in exercise.direct_questions:
                    assert answers["questions"][question.id]["gap_feedback"] == exercise.metadata.feedback.gaps.get(question.source_label)
                for item in exercise.items:
                    for question in item.questions:
                        expected = item.metadata.feedback.gaps.get(
                            question.source_label,
                            exercise.metadata.feedback.gaps.get(question.source_label),
                        )
                        assert answers["questions"][question.id]["gap_feedback"] == expected
                for _, attrs in page.elements:
                    for description in attrs.get("aria-describedby", "").split():
                        assert description in page.ids
    assert len(ids) == len(exercises)
    assert {path: sha256(path.read_bytes()).hexdigest() for path in sources} == sources
    first_build = {
        path.relative_to(output): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    }
    build_site(documents, output, people=people)
    assert {
        path.relative_to(output): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    } == first_build

@pytest.mark.snapshot
def test_fixed_sources_render_without_raw_markers_and_with_resolvable_links(
    tmp_path: Path,
    documents: list[Document],
    synthetic_documents: list[Document],
    snapshot_people: People,
    synthetic_people: People,
) -> None:
    samples = (
        ("snapshot", documents, snapshot_people),
        ("synthetic", synthetic_documents, synthetic_people),
    )
    for name, sample, people in samples:
        output = tmp_path / name
        build_site(sample, output, people=people)
        pages = {path: Page(path.read_text()) for path in output.rglob("*.html")}
        for path, page in pages.items():
            source = path.read_text()
            public_page = path.relative_to(output) in {
                Path("index.html"), Path("about/index.html"), Path("404.html"),
            }
            assert source.count("data-site-navigation") == (0 if public_page else 1)
            assert source.count("data-page-content") == 1
            assert "<!-- agrarian" not in source
            assert 'class="correct-answer"' not in source
            assert "[x]" not in source
            assert "@@" not in source
            for link in page.links:
                target = urlsplit(link)
                resolved = local_link_target(output, path, link)
                if resolved is None:
                    continue
                assert resolved.is_file(), f"{path}: unresolved link {link}"
                if target.fragment:
                    assert target.fragment in pages[resolved].ids, (
                        f"{path}: missing fragment {link}"
                    )


def test_public_pages_exclude_course_runtime_and_traversal(
    tmp_path, synthetic_documents, synthetic_people,
):
    documents = synthetic_documents
    output = tmp_path / "site"
    build_site(documents, output, people=synthetic_people)
    module = Page((output / documents[0].slug / "index.html").read_text())
    expected_data = json.loads(module.scripts["site-data"])
    assert expected_data["modules"] == {
        doc.slug: [entry.id for section in doc.sections for entry in section.exercises]
        for doc in documents
    }
    assert expected_data["module"] == documents[0].slug
    for path in (Path("index.html"), Path("about/index.html"), Path("404.html")):
        page = Page((output / path).read_text())
        if path == Path("index.html"):
            data = json.loads(page.scripts["site-data"])
            assert set(data) == {"modules", "exercise_urls"}
            assert data["modules"] == expected_data["modules"]
            scripts = [attrs for tag, attrs in page.elements if tag == "script" and "src" in attrs]
            assert [attrs["src"] for attrs in scripts] == ["assets/progress.js", "assets/home.js"]
            assert all("defer" in attrs for attrs in scripts)
            progress = [attrs for _, attrs in page.elements if attrs.get("class") == "contents-progress"]
            assert len(progress) == len(documents) and all("hidden" in attrs for attrs in progress)
        else:
            assert "site-data" not in page.scripts
            assert not any(tag == "script" for tag, _ in page.elements)
        assert "answer-key" not in page.scripts
        assert not any(
            attrs.get("rel") in {"prev", "next"} or "data-course-terminal" in attrs
            for _, attrs in page.elements
        )
        assert not any(attrs.get("id") == "exercise-form" for _, attrs in page.elements)
        assert not any(
            "course-panel" in attrs.get("class", "").split() or "data-site-navigation" in attrs
            or any(name.startswith("data-progress-") for name in attrs)
            for tag, attrs in page.elements
        )
        assert any("public-layout" in attrs.get("class", "").split() for _, attrs in page.elements)
        expected_title = "Academic Writing for Agrarian Sciences | CorAgrarian"
        if path.parent.name == "about":
            expected_title = "About · " + expected_title
        elif path.name == "404.html":
            expected_title = "Page not found · " + expected_title
        assert page.title == expected_title


@pytest.mark.snapshot
def test_home_and_about_public_content(tmp_path, documents, snapshot_people):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    home_source = (output / "index.html").read_text()
    home = Page(home_source)
    assert "course" in home.ids
    rows = [attrs for _, attrs in home.elements if attrs.get("class") == "contents-link"]
    assert len(rows) == 4
    start = rows[0]
    assert "project-start" not in home_source and "project-actions" not in home_source
    hero = home_source.split('<div class="home-hero-copy">', 1)[1].split("</div>", 1)[0]
    assert hero.count("<a ") == 1
    assert hero.lstrip().startswith('<p class="eyebrow">Self-study course</p>')
    assert 'href="introduction/index.html"><span data-home-entry-label>Begin with Introduction</span>' in hero
    assert "CorAgrarian Academic Writing" not in home_source
    assert "Linguistic and rhetorical analysis" not in home_source
    assert '<ol class="course-contents" role="list">' in home_source
    assert "Course contents" in home_source and "Explore the course" not in home_source
    assert "Start here" not in home_source and ">Explore" not in home_source
    assert 'class="programme-' not in home_source
    assert "About the project" not in home_source
    first = min(documents, key=lambda document: (document.order, document.slug))
    assert (output / start["href"]).resolve() == output / first.slug / "index.html"
    assert any(attrs.get("href") == "about/index.html" for _, attrs in home.elements)
    assert "Start the course" not in home_source
    assert "About the corpus and research" in home_source
    assert (
        "Study how research articles in English are organised and practise the "
        "language used in each section. The course is designed for students and "
        "researchers in the Agrarian Sciences."
    ) in hero
    assert [row["href"] for row in rows] == [
        "introduction/index.html", "methods/index.html", "results/index.html",
        "discussion/index.html",
    ]
    for label in ("Introduction", "Methods", "Results", "Discussion"):
        assert f'<strong class="contents-title">{label}</strong>' in home_source
    for number, document in enumerate(sorted(documents, key=lambda doc: (doc.order, doc.slug)), 1):
        exercise_count = sum(len(section.exercises) for section in document.sections)
        assert f'>{number:02d}</span>' in home_source
        assert document.summary
        assert f'<span class="contents-summary">{document.summary}</span>' in home_source
        subsection_count = len(document.sections)
        assert (
            f"{subsection_count} subsection{'s' if subsection_count != 1 else ''}"
            f" · {exercise_count} exercises"
        ) in home_source
        module_page = Page((output / document.slug / "index.html").read_text())
        assert ("h1", document.title) in module_page.headings
    public_pages = (
        (output / "index.html", home),
        (output / "about/index.html", Page((output / "about/index.html").read_text())),
    )
    for path, page in public_pages:
        header_links = [attrs for tag, attrs in page.regions["header"] if tag == "a"]
        course = next(attrs for attrs in header_links if attrs.get("class") == "course-link")
        target = urlsplit(course["href"])
        assert target.fragment == "course"
        assert (path.parent / target.path).resolve() == output / "index.html"
        assert any(attrs.get("class") == "about-link" for attrs in header_links)
    for detail in (
        "About this resource", "Research context", "Institutional context", "Funding and support",
        "APQ-01173-22", "FUNDEP", "Escrita acadêmica em língua inglesa nas ciências agrárias",
    ):
        assert detail not in home_source.split("<main", 1)[1].split("</main>", 1)[0]
    about_source = (output / "about/index.html").read_text()
    about = Page(about_source)
    assert '<h1>About Academic Writing for Agrarian Sciences</h1>' in about_source
    assert "Modules are organised around major sections of research articles." in about_source
    assert "grammar, vocabulary and phraseology used to realise them" in about_source
    assert "The available modules cover" not in about_source
    assert {
        "research-heading", "corpus-heading", "materials-heading",
        "team", "data-platform", "licensing-heading", "facts-heading",
    } <= about.ids
    assert [text for tag, text in about.headings if tag == "h2"] == [
        "The research project", "CorAgrarian", "Pedagogical materials", "Project information",
        "Research team", "Data and platform", "Software and licensing",
    ]
    for old_heading in (
        "About the resource", "Research behind the resource", "From research to learning",
        "Project at a glance", "Source and reuse",
    ):
        assert old_heading not in about_source
    assert 'href="https://github.com/coragrarian/academicwriting"' in about_source
    assert (
        "Escrita acadêmica em língua inglesa nas ciências agrárias: "
        "necessidades e insumos para aplicações pedagógicas"
    ) in about_source
    for fact in (
        "APQ-01173-22", "UFMG", "FUNDEP", "Executing institutions", "Fund administrator", "UFVJM", "UFRGS",
        "FAPEMIG", "CAPES", "lexical and syntactic", "rhetorical functions",
        "English-language research articles published in high-impact journals", "classroom use",
        "Fundação de Amparo à Pesquisa do Estado de Minas Gerais (FAPEMIG)",
        "Coordenação de Aperfeiçoamento de Pessoal de Nível Superior (CAPES)",
        "Universidade Federal dos Vales do Jequitinhonha e Mucuri (UFVJM)",
        "Universidade Federal do Rio Grande do Sul (UFRGS)",
        "independent online study", "undergraduate and postgraduate",
    ):
        assert fact in about_source
    assert "Original software is licensed under MIT" in about_source
    assert "original teaching content is licensed under CC BY-NC-SA 4.0" in about_source
    assert "third-party material retain their own rights" in about_source
    assert any(tag == "dl" for tag, _ in about.regions["main"])
    assert sum(tag == "img" for tag, _ in about.regions["main"]) == 4
    assert "contact" not in about.ids
    assert "mailto:" not in about_source and "Coming soon" not in about_source
    assert not any(
        attrs.get("class") == "nav-home" and "aria-current" in attrs
        for _, attrs in about.elements
    )
    assert any(
        attrs.get("class") == "about-link" and attrs.get("aria-current") == "page"
        for _, attrs in about.elements
    )


def test_home_research_action_reuses_directional_navigation(
    tmp_path, synthetic_documents, synthetic_people,
):
    output = tmp_path / "site"
    build_site(synthetic_documents, output, people=synthetic_people)
    source = (output / "index.html").read_text()
    action = next(
        attrs for tag, attrs in Page(source).elements
        if tag == "a" and "project-detail-link" in attrs.get("class", "").split()
    )
    assert "directional-link" in action["class"].split()
    assert action["href"] == "about/index.html"
    for document in synthetic_documents:
        module = Page((output / document.slug / "index.html").read_text())
        navigation = [
            attrs for tag, attrs in module.elements
            if tag == "a" and attrs.get("rel") in {"prev", "next"}
        ]
        assert len(navigation) == 2
        assert all(
            "directional-link" in attrs.get("class", "").split()
            for attrs in navigation
        )


@pytest.mark.snapshot
def test_public_team_uses_named_roles_and_anonymous_member_slots(
    tmp_path, documents, snapshot_people,
):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    names = ["Deise Prina Dutra", "Gustavo Leal Teixeira", "Danilo Duarte Costa", "Jhonatan H. Lopes"]
    home_source = (output / "index.html").read_text()
    about_source = (output / "about/index.html").read_text()
    home, about = Page(home_source), Page(about_source)
    assert [text for tag, text in home.headings if tag == "h2"] == [
        "Course contents", "The CorAgrarian corpus",
    ]
    assert not any(name in home_source for name in names)
    assert not {"people-heading", "team", "data-platform"} & home.ids
    assert "person-portrait" not in home_source
    assert [text for tag, text in about.headings if tag == "h4"] == names[:3] + ["Research team member"] * 6
    assert [text for tag, text in about.headings if tag == "h3"] == [
        "Coordinators", "Members", "Jhonatan H. Lopes",
    ]
    assert about_source.count('class="person-role">Coordinator') == 3
    assert "Data processing and web development" in about_source
    for source in (home_source, about_source):
        assert "Data curation and web development" not in source
        assert 'class="person-affiliation"' not in source
        assert 'class="person-profile"' not in source
    assert "Details to be added" not in home_source
    assert about_source.count("Details to be added") == 6
    assert 'href="about/index.html#team"' not in home_source
    project = home_source.split('aria-labelledby="project-heading"', 1)[1].split("</section>", 1)[0]
    assert project.count("<p>") == 1
    assert (
        "CorAgrarian is a specialised corpus of English-language research articles "
        "published in high-impact journals in the Agrarian Sciences and one of the "
        "empirical resources informing this course. Corpus "
        "evidence is used alongside published research examples and academic-writing "
        "scholarship throughout the materials."
    ) in project
    assert "Jhonatan cleans and organises" not in about_source
    assert "person-contribution" not in about_source
    for page, count in ((home, 0), (about, 4)):
        portraits = [attrs for _, attrs in page.elements if attrs.get("class") == "person-portrait"]
        assert len(portraits) == count and all(attrs.get("aria-hidden") == "true" for attrs in portraits)
    entries = about_source.split('<li class="person">')[1:]
    filenames = [
        "deise-prina-dutra.jpg", "gustavo-leal-teixeira.webp",
        "danilo-duarte-costa.jpg", "jhonatan-h-lopes.jpg",
    ]
    for name, filename, source in zip(names, filenames, entries, strict=True):
        person = Page(source.split("</li>", 1)[0])
        assert any(text == name for _, text in person.headings)
        images = [attrs for tag, attrs in person.elements if tag == "img"]
        assert len(images) == 1 and images[0]["alt"] == ""
        assert images[0]["src"].endswith("assets/people/" + filename)
        asset = (output / "about" / images[0]["src"]).resolve()
        assert asset.is_relative_to(output) and asset.is_file()
        assert asset.read_bytes() == (ROOT / "static/people" / filename).read_bytes()
    for source in about_source.split('<li class="person person--pending">')[1:]:
        assert "person-portrait" not in source.split("</li>", 1)[0]


@pytest.mark.parametrize("path", ["index.html", "about/index.html"])
def test_people_component_supports_optional_portrait_and_metadata(
    tmp_path, synthetic_documents, monkeypatch, path, synthetic_people,
):
    documents = synthetic_documents
    assets = tmp_path / "static"
    shutil.copytree(ROOT / "static", assets)
    (assets / "people").mkdir(exist_ok=True)
    # A local PNG fixture exercises asset routing, without fetching a person's image.
    portrait = assets / "people/test-portrait.png"
    portrait.write_bytes((ROOT / "static/institutions/logo-ufmg-fale.png").read_bytes())
    people = synthetic_people
    person = replace(
        people.coordinators[0], portrait="people/test-portrait.png",
        affiliation="Verified test affiliation", profile_url="https://example.org/profile",
        contribution="Verified test contribution",
    )
    monkeypatch.setattr(renderer, "STATIC", assets)
    people = replace(
        people,
        coordinators=(person, *(replace(member, portrait=None) for member in people.coordinators[1:])),
        data_platform=replace(people.data_platform, portrait=None),
    )
    output = tmp_path / "site"
    build_site(documents, output, people=people)
    page_path = output / path
    page = Page(page_path.read_text())
    images = [
        attrs for tag, attrs in page.elements
        if tag == "img" and attrs.get("src", "").endswith("people/test-portrait.png")
    ]
    if path == "index.html":
        assert not images
        for value in (person.name, person.affiliation, person.contribution, person.profile_url):
            assert value not in page_path.read_text()
        return
    assert len(images) == 1
    image = images[0]
    assert image["alt"] == ""
    assert (page_path.parent / image["src"]).resolve().read_bytes() == portrait.read_bytes()
    assert int(image["width"]) > 0 and int(image["height"]) > 0
    assert "Verified test affiliation" in page_path.read_text()
    assert "Verified test contribution" in page_path.read_text()
    assert any(attrs.get("class") == "person-portrait" and attrs.get("aria-hidden") == "true" for _, attrs in page.elements)
    assert sum(attrs.get("class") == "person-portrait" for _, attrs in page.elements) == 1
    assert any(attrs.get("href") == person.profile_url for _, attrs in page.elements)


def test_home_contents_follow_supplied_modules_and_preserve_unrecognised_titles(
    tmp_path, synthetic_documents, synthetic_people,
):
    # A reduced, reordered course catches canonical paths or counts baked into Home.
    alpha, beta = synthetic_documents[:2]
    modules = [
        replace(alpha, title="The Alpha section", order=10, summary='Comparing labels & <script>values</script>.'),
        replace(beta, title="Neutral descriptions", order=0),
    ]
    output = tmp_path / "site"
    build_site(modules, output, people=synthetic_people)
    source = (output / "index.html").read_text()
    home = Page(source)
    start = next(attrs for _, attrs in home.elements if attrs.get("class") == "contents-link")
    assert start["href"] == "beta/index.html"
    assert 'href="beta/index.html"><span data-home-entry-label>Begin with Neutral descriptions</span>' in source
    facts = source.split('<ul class="home-facts"', 1)[1].split("</ul>", 1)[0]
    assert f'<li>{len(modules)} modules</li>' in facts
    exercise_total = sum(len(section.exercises) for module in modules for section in module.sections)
    assert f'<li>{exercise_total} interactive exercises</li>' in facts
    assert '<li>Free, self-paced study</li>' in facts
    rows = source.split('<ol class="course-contents" role="list">', 1)[1].split("</ol>", 1)[0]
    rows = rows.split("<li>")[1:]
    assert len(rows) == 2
    for number, (row, module) in enumerate(zip(rows, reversed(modules), strict=True), 1):
        assert f'>{number:02d}</span>' in row
        assert f'href="{module.slug}/index.html"' in row
        label = "Neutral descriptions" if number == 1 else "Alpha"
        assert f'<strong class="contents-title">{label}</strong>' in row
        assert row.count("<a ") == 1 and "<button" not in row
        assert row.index("<a ") < row.index("contents-title") < row.index("</a>")
        if module.summary is None:
            assert "contents-summary" not in row
        else:
            assert (
                '<span class="contents-summary">Comparing labels &amp; '
                '&lt;script&gt;values&lt;/script&gt;.</span>'
            ) in row
            assert "aria-hidden" not in row.split('class="contents-summary"', 1)[1].split("</span>", 1)[0]
            assert row.index("contents-title") < row.index("contents-summary") < row.index("contents-counts")
        subsection_count = len(module.sections)
        subsection_label = "subsection" if subsection_count == 1 else "subsections"
        exercise_count = sum(len(section.exercises) for section in module.sections)
        exercise_label = "exercise" if exercise_count == 1 else "exercises"
        assert f"{subsection_count} {subsection_label} · {exercise_count} {exercise_label}" in row


@pytest.mark.parametrize(("path", "title", "description"), [
    (
        "index.html", "Academic Writing for Agrarian Sciences | CorAgrarian",
        "An interactive self-study resource for students and researchers in the Agrarian Sciences, informed by the CorAgrarian corpus, published research and academic-writing scholarship.",
    ),
    (
        "about/index.html", "About · Academic Writing for Agrarian Sciences | CorAgrarian",
        "Research, CorAgrarian, pedagogical materials, project information and the research team behind Academic Writing for Agrarian Sciences.",
    ),
    (
        "methods/index.html", "The Methods section · Academic Writing for Agrarian Sciences | CorAgrarian",
        "The Methods section: interactive academic-writing activities for Agrarian Sciences research articles.",
    ),
    (
        "methods/purpose-of-the-methods-section/index.html",
        "Purpose of the Methods section · Academic Writing for Agrarian Sciences | CorAgrarian",
        "Academic-writing activities on “Purpose of the Methods section” in the module “The Methods section”.",
    ),
    (
        "methods/purpose-of-the-methods-section/exercise-1/index.html",
        "Exercise 1: Purpose of the Methods section · Academic Writing for Agrarian Sciences | CorAgrarian",
        "Interactive exercise 1 on “Purpose of the Methods section” in the module “The Methods section”.",
    ),
])
@pytest.mark.snapshot
def test_publication_metadata_for_each_page_type(
    tmp_path, documents, path, title, description, snapshot_people,
):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    page = Page((output / path).read_text())
    assert page.title == title
    metadata = {}
    for tag, attrs in page.elements:
        if tag != "meta":
            continue
        key = attrs.get("name") or attrs.get("property")
        if key:
            assert key not in metadata, f"Duplicate metadata: {key}"
            metadata[key] = attrs["content"]
    canonical = PRODUCTION_URL + path.removesuffix("index.html")
    links = [attrs for tag, attrs in page.elements if tag == "link"]
    assert [link["href"] for link in links if link["rel"] == "canonical"] == [canonical]
    assert metadata["description"] == metadata["og:description"] == metadata["twitter:description"] == description
    assert metadata["og:title"] == metadata["twitter:title"] == title
    assert metadata["og:url"] == canonical
    assert metadata["og:type"] == "website"
    assert metadata["og:site_name"] == "CorAgrarian"
    assert metadata["og:image"] == metadata["twitter:image"] == PRODUCTION_URL + "assets/social-preview.png"
    assert metadata["og:image:width"] == "1200" and metadata["og:image:height"] == "630"
    assert metadata["og:image:alt"] == metadata["twitter:image:alt"]
    assert "Academic Writing for Agrarian Sciences" in metadata["og:image:alt"]
    assert metadata["twitter:card"] == "summary_large_image"
    assert "twitter:site" not in metadata and "author" not in metadata
    assert "robots" not in metadata
    for rel, filename in (("icon", "favicon.svg"), ("apple-touch-icon", "apple-touch-icon.png")):
        icons = [link for link in links if link["rel"] == rel]
        assert len(icons) == 1
        assert (output / path).parent.joinpath(icons[0]["href"]).resolve() == output / "assets" / filename
    assert f'--accent: {metadata["theme-color"]};' in (output / "assets/styles.css").read_text()


def test_publication_assets_are_local_and_sized_for_their_purpose(
    tmp_path, synthetic_documents, synthetic_people,
):
    documents = synthetic_documents
    output = tmp_path / "site"
    build_site(documents, output, people=synthetic_people)
    favicon = ET.parse(output / "assets/favicon.svg").getroot()
    _, _, width, height = map(float, favicon.attrib["viewBox"].split())
    assert width == height > 0
    paths = favicon.findall("{http://www.w3.org/2000/svg}path")
    assert len(paths) == 1 and paths[0].get("fill-rule") == "evenodd"
    assert {node.tag.split("}")[-1] for node in favicon.iter()} == {"svg", "path", "style", "title"}
    for path in output.rglob("*.html"):
        page = Page(path.read_text())
        [(mark, home)] = [
            (image, link) for image, link in page.image_links
            if image.get("class") == "site-mark"
        ]
        assert mark["alt"] == "" and home["class"] == "site-name"
        assert local_link_target(output, path, mark["src"]) == output / "assets/favicon.svg"
        assert local_link_target(output, path, home["href"]) == output / "index.html"
    for filename, dimensions, limit in (
        ("social-preview.png", (1200, 630), 200_000),
        ("apple-touch-icon.png", (180, 180), 20_000),
    ):
        data = (output / "assets" / filename).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", data[16:24]) == dimensions
        assert len(data) < limit
    assert not (output / "tools").exists()
    assert not list(output.rglob("*.webmanifest"))


def test_not_found_is_a_public_fallback_with_safe_recovery_links(
    tmp_path, synthetic_documents, synthetic_people,
):
    documents = synthetic_documents
    output = tmp_path / "site"
    build_site(documents, output, people=synthetic_people)
    path = output / "404.html"
    page = Page(path.read_text())
    assert page.headings == [("h1", "Page not found")]
    assert "The page you requested does not exist or may have moved." in path.read_text()
    assert not page.scripts
    assert not any(tag == "script" or "course-panel" in attrs.get("class", "").split() for tag, attrs in page.elements)
    assert any(attrs.get("name") == "robots" and attrs.get("content") == "noindex" for _, attrs in page.elements)
    assert not any(attrs.get("rel") == "canonical" or attrs.get("property") == "og:url" for _, attrs in page.elements)
    assert not any(attrs.get("aria-current") == "page" for _, attrs in page.elements)
    actions = [attrs["href"] for tag, attrs in page.regions["main"] if tag == "a"]
    assert actions == [PRODUCTION_URL, PRODUCTION_URL + "#course"]
    # Fixed production paths also protect the shell at arbitrary missing depths.
    for tag, attrs in page.elements:
        if tag in {"img", "link"}:
            href = attrs.get("href") or attrs.get("src")
            assert href.startswith(PRODUCTION_URL + "assets/")
            assert local_link_target(output, path, href).is_file()


def test_sitemap_contains_exactly_the_normal_content_in_course_order(tmp_path, course_inputs):
    documents, people = course_inputs
    output = tmp_path / "site"
    build_site(documents, output, people=people)
    root = ET.parse(output / "sitemap.xml").getroot()
    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    assert root.tag == namespace + "urlset"
    urls = [node.find(namespace + "loc").text for node in root]
    paths = ["", "about/"]
    for document in sorted(documents, key=lambda doc: (doc.order, doc.slug)):
        paths.append(f"{document.slug}/")
        for section in document.sections:
            paths.append(f"{document.slug}/{section.slug}/")
            paths.extend(f"{document.slug}/{section.slug}/{exercise.slug}/" for exercise in section.exercises)
    assert len(urls) == len(set(urls)) == len(paths)
    assert urls == [PRODUCTION_URL + path for path in paths]
    for node in root:
        assert node.tag == namespace + "url"
        assert [child.tag for child in node] == [namespace + "loc"]
    for url in urls:
        assert url.startswith(PRODUCTION_URL) and url.endswith("/")
        assert local_link_target(output, output / "index.html", url).is_file()
    assert not (output / "robots.txt").exists()


@pytest.mark.snapshot
def test_fixed_sitemaps_exclude_fallback_and_preview_urls(
    tmp_path: Path,
    documents: list[Document],
    synthetic_documents: list[Document],
    snapshot_people: People,
    synthetic_people: People,
) -> None:
    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    samples = (
        ("snapshot", documents, snapshot_people),
        ("synthetic", synthetic_documents, synthetic_people),
    )
    for name, sample, people in samples:
        output = tmp_path / name
        build_site(sample, output, people=people)
        root = ET.parse(output / "sitemap.xml").getroot()
        urls = [node.find(namespace + "loc").text for node in root]
        assert not any("404" in url or "localhost" in url or "127.0.0.1" in url for url in urls)


@pytest.mark.snapshot
def test_global_footer_has_portable_institutional_and_utility_links(
    tmp_path, documents, snapshot_people,
):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    destinations = {
        "logo-ufmg-fale.png": ("https://www.ufmg.br/", "UFMG (Faculdade de Letras)"),
        "logo-ufvjm.png": ("https://portal.ufvjm.edu.br/", "UFVJM"),
        "logo-ufrgs.svg": ("https://www.ufrgs.br/", "UFRGS"),
        "logo-fapemig.png": ("https://fapemig.br/", "FAPEMIG"),
        "logo-capes.png": ("https://www.gov.br/capes/pt-br/", "CAPES"),
        "logo-inpact.svg": ("https://www.inpact.net.br/", "Inpact"),
    }
    for path in output.rglob("*.html"):
        source = path.read_text()
        page = Page(source)
        assert sum(tag == "footer" for tag, _ in page.elements) == 1
        assert source.index("</main>") < source.index('<footer class="site-footer">')
        assert not any(tag == "img" and "institution-logo" in attrs.get("class", "").split() for tag, attrs in page.regions["main"])
        footer_images = [attrs for tag, attrs in page.regions["footer"] if tag == "img"]
        image_links = [(image, link) for image, link in page.image_links if image in footer_images]
        assert len(image_links) == len(footer_images) == len(destinations)
        for image, link in image_links:
            href, name = destinations[Path(image["src"]).name]
            assert link["href"] == href
            assert "target" not in link
            assert image["alt"] == name
        utility_links = [attrs["href"] for tag, attrs in page.regions["footer"] if tag == "a"]
        repository_url = "https://github.com/coragrarian/academicwriting"
        external_links = {
            "github.com/coragrarian/academicwriting": repository_url,
            "CC BY-NC-SA 4.0": f"{repository_url}/blob/main/LICENSES/CC-BY-NC-SA-4.0.txt",
            "MIT": f"{repository_url}/blob/main/LICENSES/MIT.txt",
        }
        assert len(utility_links) == len(set(utility_links)) == len(destinations) + len(external_links)
        assert {href for href, _ in destinations.values()} | set(external_links.values()) <= set(utility_links)
        footer = source.split('<footer class="site-footer">', 1)[1].split("</footer>", 1)[0]
        footer_text = " ".join(re.sub(r"<[^>]+>", "", footer).split())
        for label, href in external_links.items():
            assert label in footer_text and href in utility_links
        for text in (
            "Use and reuse", "Course materials", "Software",
            "Executing institutions", "Funding agencies", "Related project",
            "Funded by FAPEMIG and CAPES. Grant APQ-01173-22.",
        ):
            assert text in footer_text
        for excluded in (
            "<strong>", "FUNDEP", "Contact", "mailto:", "#team", "Cite this resource",
            "doi.org", "Version", "[Year]", "[Surname", "[record]", "[date]", "FAPEMIG reference",
            "Developed and supported by", "Project", "About the course", "Corpus and research",
            "Source code on GitHub", "Third-party rights and notices",
            "Website developed at the Faculdade de Letras, Universidade Federal de Minas Gerais.",
        ):
            assert excluded not in footer
        icon = next(attrs for tag, attrs in page.regions["footer"] if tag == "svg")
        assert icon["aria-hidden"] == "true" and icon["focusable"] == "false"
        assert not any(tag == "figcaption" for tag, _ in page.elements)


@pytest.mark.parametrize("path", [
    "index.html", "about/index.html", "alpha/index.html",
    "alpha/choosing-a-label/index.html",
    "alpha/choosing-a-label/exercise-1/index.html",
])
def test_institutional_images_are_portable_and_unmodified(
    tmp_path, synthetic_documents, path, synthetic_people,
):
    documents = synthetic_documents
    output = tmp_path / "site"
    build_site(documents, output, people=synthetic_people)
    page_path = output / path
    page = Page(page_path.read_text())
    images = [attrs for tag, attrs in page.elements if tag == "img" and "institution-logo" in attrs.get("class", "").split()]
    assert {Path(attrs["src"]).name for attrs in images} == {
        "logo-ufmg-fale.png", "logo-ufvjm.png", "logo-ufrgs.svg",
        "logo-fapemig.png", "logo-capes.png", "logo-inpact.svg",
    }
    for attrs in images:
        assert attrs["alt"]
        image = (page_path.parent / attrs["src"]).resolve()
        assert image.is_relative_to(output) and image.is_file()
        source = ROOT / "static/institutions" / image.name
        source_bytes = source.read_bytes()
        assert image.read_bytes() == source_bytes
        if image.suffix == ".svg":
            root = ET.fromstring(source_bytes)
            _, _, width, height = map(float, root.attrib["viewBox"].split())
            assert float(attrs["width"]) / float(attrs["height"]) == pytest.approx(width / height)
            # The local vector must be self-contained, without active content.
            assert not any(
                node.tag.split("}")[-1] in {"script", "foreignObject", "image", "use"}
                or any(key.split("}")[-1] == "href" or key.startswith("on") for key in node.attrib)
                for node in root.iter()
            )
        else:
            # PNG's IHDR stores intrinsic dimensions as big-endian integers.
            assert int(attrs["width"]) == int.from_bytes(source_bytes[16:20])
            assert int(attrs["height"]) == int.from_bytes(source_bytes[20:24])


def test_single_module_build_remains_available(tmp_path, synthetic_documents, synthetic_people):
    document = synthetic_documents[1]
    output = tmp_path / "site"
    build_site(document, output, people=synthetic_people)
    sequence = course_sequence([document])
    assert len(list(output.rglob("*.html"))) == len(sequence) + 3
    assert (output / "about/index.html").is_file()
    path = output / sequence[-1]
    page = Page(path.read_text())
    terminal = next(attrs for _, attrs in page.elements if "data-course-terminal" in attrs)
    assert (path.parent / terminal["href"]).resolve() == output / "index.html"
    assert not any(attrs.get("rel") == "next" for _, attrs in page.elements)
    urls = [node.text for node in ET.parse(output / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert urls == [PRODUCTION_URL, PRODUCTION_URL + "about/"] + [
        PRODUCTION_URL + path.as_posix().removesuffix("index.html") for path in sequence
    ]


def test_whole_course_navigation_graph(tmp_path, course_inputs):
    documents, people = course_inputs
    output = (tmp_path / "study").resolve()
    build_site(documents, output, people=people)
    sequence = course_sequence(documents)
    assert len(sequence) == len(set(sequence))
    assert Path("about/index.html") not in sequence
    home = Path("index.html")
    home_page = Page((output / home).read_text())
    entry = next(attrs for _, attrs in home_page.elements if attrs.get("class") == "contents-link")
    assert entry["href"] == sequence[0].as_posix()
    targets = {path: navigation_targets(output, path) for path in sequence}
    module_paths = {Path(doc.slug) / "index.html" for doc in documents}
    section_paths = {Path(doc.slug) / section.slug / "index.html" for doc in documents for section in doc.sections}
    for index, path in enumerate(sequence):
        previous, following, terminal = targets[path]
        assert previous == (sequence[index - 1] if index else home), path
        assert following == (sequence[index + 1] if index + 1 < len(sequence) else home), path
        assert previous != path and following != path, path
        assert terminal == (index == len(sequence) - 1), path
        source = (output / path).read_text()
        if terminal:
            assert "Back to contents" in source, path
            assert not any(attrs.get("rel") == "next" for _, attrs in Page(source).elements), path
        else:
            assert targets[following][0] == path, (path, following)
            if following in module_paths:
                assert "Next module" in source, path
            elif following in section_paths and path not in module_paths:
                assert "Next subsection" in source, path

    visited = []
    current = Path(entry["href"])
    while current != home:
        assert current not in visited, f"Course navigation revisited {current}"
        visited.append(current)
        current = targets[current][1]
    assert visited == sequence
    assert not any(
        attrs.get("rel") == "next" for _, attrs in Page((output / home).read_text()).elements
    )

    backwards = []
    current = sequence[-1]
    while current != home:
        assert current not in backwards, f"Previous navigation revisited {current}"
        backwards.append(current)
        current = targets[current][0]
    assert backwards == list(reversed(sequence))


@pytest.mark.snapshot
def test_orientation_purpose_display_order_preserves_answer_keys(
    tmp_path, documents, snapshot_people,
):
    exercise = documents[0].sections[0].exercises[0]
    before = asdict(exercise)
    output = tmp_path / "study"
    build_site(documents, output, people=snapshot_people)
    assert asdict(exercise) == before
    path = output / "introduction/the-introduction-section-of-research-papers/exercise-1/index.html"
    page = Page(path.read_text())
    controls = [attrs["data-question"] for _, attrs in page.elements if "data-question" in attrs]
    assert controls == ["context-q4", "context-q2", "context-q1", "context-q3"]
    questions = json.loads(page.scripts["answer-key"])["questions"]
    assert {identifier: question["expected"] for identifier, question in questions.items()} == {
        "context-q1": [0],  # A: background
        "context-q2": [1],  # B: previous research
        "context-q3": [2],  # C: gap
        "context-q4": [3],  # D: objectives
    }
    assert [questions[identifier]["label"] for identifier in controls] == [
        "Match 1", "Match 2", "Match 3", "Match 4"
    ]


@pytest.mark.parametrize("interaction", [
    "- [x] Yes\n- [ ] No",
    (
        "| Label | Sentence |\n| --- | --- |\n| A | First |\n| B | Second |\n| C | Third |\n\n"
        "**Purposes:**\n\n- <mark class=\"correct-answer\">A</mark> One\n"
        "- <mark class=\"correct-answer\">B</mark> Two\n"
        "- <mark class=\"correct-answer\">C</mark> Three"
    ),
])
@pytest.mark.snapshot
def test_presentation_order_does_not_restrict_alternative_module_sources(
    tmp_path, interaction, introduction, snapshot_people,
):
    source = (
        f"---\nid: {introduction.slug}\ntitle: {introduction.title}\n"
        f"order: {introduction.order}\n---\n\n"
        f"# {introduction.title}\n\n"
        f"## {introduction.sections[0].title}\n\n"
        "### Exercise 1\n\n" + interaction
    )
    output = tmp_path / "site"
    build_site(parse_document(source), output, people=snapshot_people)
    assert len(list(output.rglob("*.html"))) == 6
    assert (output / "about/index.html").is_file()


def test_slash_title_breaks_keep_text_and_html_escaping(tmp_path, synthetic_people):
    document = parse_document(
        "# Module\n\n## Context/background\n\n### Exercise 1\n\n- [x] Yes\n- [ ] No"
    )
    document.sections[0].title = "Context/background & <script>title</script>"
    output = tmp_path / "site"
    build_site(document, output, people=synthetic_people)
    for path in output.rglob("*.html"):
        assert "<script>title</script>" not in path.read_text()
    for path in [
        output / document.slug / "index.html",
        output / document.slug / document.sections[0].slug / "index.html",
    ]:
        rendered = path.read_text()
        assert "Context/<wbr>background" in rendered
        assert (
            "Context/background &amp; &lt;script&gt;title&lt;/script&gt;"
            in rendered.replace("<wbr>", "")
        )


@pytest.mark.snapshot
def test_normal_cli_discovers_all_modules(tmp_path):
    shutil.copytree(SNAPSHOT_COURSE, tmp_path / "exercises")
    shutil.copyfile(SNAPSHOT_COURSE / "people.yml", tmp_path / "people.yml")
    result = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "--output", str(tmp_path / "site")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Modules: 4; subsections: 11; exercises: 39" in result.stdout
    assert "Learning pages: 54" in result.stdout
    assert "Content pages: 56; HTML files including 404: 57" in result.stdout
    assert len(list((tmp_path / "site").rglob("*.html"))) == 57


@pytest.mark.snapshot
def test_discussion_follows_results_and_terminates_course(tmp_path, documents, snapshot_people):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    section = Path("discussion/the-discussion-section-of-research-papers")
    transition = [
        Path("results/grammar-and-vocabulary-in-the-results-section/exercise-7/index.html"),
        Path("discussion/index.html"),
        section / "index.html",
        section / "exercise-1/index.html",
    ]
    sequence = course_sequence(documents)
    assert sequence[-12:-8] == transition
    assert sequence[-1] == section / "exercise-9/index.html"
    for current, following in pairwise(transition):
        assert navigation_targets(output, current)[1:] == (following, False)
        assert navigation_targets(output, following)[0] == current
    final = sequence[-1]
    assert navigation_targets(output, final) == (
        section / "exercise-8/index.html", Path("index.html"), True,
    )
    assert "Back to contents" in (output / final).read_text()


@pytest.mark.snapshot
def test_discussion_preserves_scientific_notation_and_inline_formatting(
    tmp_path, discussion, snapshot_people,
):
    output = tmp_path / "site"
    build_site(discussion, output, people=snapshot_people)
    section = output / discussion.slug / discussion.sections[0].slug
    matching = (section / "exercise-1/index.html").read_text()
    assert '<table class="matching-sentences">' in matching
    assert "<em>Q</em><sub>10-soil</sub>" in matching
    assert "<strong>is consistent with</strong>" in (section / "exercise-2/index.html").read_text()
    assert "N₂O" in (section / "exercise-3/index.html").read_text()
    assert "CO₂" in (section / "exercise-7/index.html").read_text()
    assert "__________ report" in (section / "exercise-8/index.html").read_text()
    assert "WFPS was &lt;60" in (section / "exercise-9/index.html").read_text()


@pytest.mark.snapshot
def test_context_and_instructions_are_outside_cards(tmp_path, methods, snapshot_people):
    build_site(methods, tmp_path / "site", people=snapshot_people)
    exercise = methods.sections[1].exercises[1]
    source = (
        tmp_path / "site" / methods.slug / methods.sections[1].slug / exercise.slug / "index.html"
    ).read_text()
    card_start = source.index('<section class="exercise-item"')
    assert source.index("In academic writing,") < card_start
    assert source.index('class="instructions"') < card_start
    assert source.count('class="exercise-item"') == 3
    assert "Exercise content" not in source


@pytest.mark.snapshot
def test_revised_objectives_and_synonyms_keep_keys_sources_and_feedback(
    tmp_path, documents, snapshot_people,
):
    output = tmp_path / "site"
    build_site(documents, output, people=snapshot_people)
    introduction = Page((output / "introduction/stating-the-objectives/exercise-1/index.html").read_text())
    key = json.loads(introduction.scripts["answer-key"])
    assert len(key["questions"]) == 1
    question = key["questions"]["context-q1"]
    assert question["kind"] == "single-choice" and question["expected"] == [2]
    assert set(question["option_feedback"]) == {"0", "1", "2"}
    assert "reduce emissions" in question["option_feedback"]["2"]
    assert any(
        attrs.get("href") == "https://www.sciencedirect.com/science/article/abs/pii/S030147971731160X"
        for _, attrs in introduction.elements
    )
    source = (output / "methods/grammar-and-vocabulary-in-the-methods-section/exercise-2/index.html").read_text()
    page = Page(source)
    key = json.loads(page.scripts["answer-key"])
    assert [group["title"] for group in key["groups"]] == ["Item A", "Item B", "Item C"]
    assert {identifier: question["expected"] for identifier, question in key["questions"].items()} == {
        "item-a-q1": [1], "item-b-q1": [2], "item-c-q1": [1],
    }
    for question in key["questions"].values():
        assert question["kind"] == "single-choice"
        assert set(question["option_feedback"]) == {"0", "1", "2"}
    assert source.count('class="instructions"') == 1
    assert "select the alternative that cannot replace the word in bold" in source
    assert "least appropriate" not in source
    for word in ("taken", "described", "presented"):
        assert f"<strong>{word}</strong>" in source
    for doi in ("10.1007/s42773-024-00312-7", "10.1016/j.aninu.2017.04.007", "10.1016/j.aninu.2017.06.010"):
        assert any(attrs.get("href") == "https://doi.org/" + doi for _, attrs in page.elements)


@pytest.mark.parametrize("directory", ["site", "site.building"])
def test_refuses_to_replace_unrecognised_directories(
    tmp_path, synthetic_documents, directory, synthetic_people,
):
    document = synthetic_documents[0]
    existing = tmp_path / directory
    existing.mkdir()
    (existing / "keep.txt").write_text("user data")
    with pytest.raises(ValueError, match="unrecognised"):
        build_site(document, tmp_path / "site", people=synthetic_people)
    assert (existing / "keep.txt").read_text() == "user data"


def test_duplicate_modules_do_not_touch_output(tmp_path, synthetic_documents, synthetic_people):
    document = synthetic_documents[0]
    output = tmp_path / "site"
    output.mkdir()
    (output / "keep.txt").write_text("unchanged")
    with pytest.raises(ValueError, match="unique module IDs"):
        build_site([document, document], output, people=synthetic_people)
    assert (output / "keep.txt").read_text() == "unchanged"


def test_json_metadata_cannot_terminate_script(tmp_path, synthetic_people):
    document = parse_document("""# Module

## Section

### Exercise 1

- [x] a) Yes
- [ ] b) No

<!-- agrarian
feedback:
  options:
    a: "</script><script>alert(1)</script>"
-->
""")
    build_site(document, tmp_path / "site", people=synthetic_people)
    path = next((tmp_path / "site").glob("module/*/exercise-1/index.html"))
    page = Page(path.read_text())
    assert json.loads(page.scripts["answer-key"])["questions"]["context-q1"]["option_feedback"][
        "0"
    ].startswith("</script>")
    assert "<script>alert(1)</script>" not in path.read_text()


def test_generated_payload_keys_match_typed_builder_contracts(tmp_path, course_inputs):
    course_documents, people = course_inputs
    output = tmp_path / "site"
    build_site(course_documents, output, people=people)
    home = Page((output / "index.html").read_text())
    assert set(json.loads(home.scripts["site-data"])) == HomeSiteData.__required_keys__
    for document in course_documents:
        module_page = Page((output / document.slug / "index.html").read_text())
        assert set(json.loads(module_page.scripts["site-data"])) == CourseSiteData.__required_keys__
        for section in document.sections:
            section_page = Page((output / document.slug / section.slug / "index.html").read_text())
            assert (
                set(json.loads(section_page.scripts["site-data"]))
                == CourseSiteData.__required_keys__
            )
            for exercise in section.exercises:
                page = Page(
                    (
                        output / document.slug / section.slug / exercise.slug / "index.html"
                    ).read_text()
                )
                assert (
                    set(json.loads(page.scripts["site-data"])) == CourseSiteData.__required_keys__
                )
                for payload in (
                    renderer._answer_data(exercise),
                    json.loads(page.scripts["answer-key"]),
                ):
                    assert set(payload) == AnswerPayload.__required_keys__
                    assert set(payload["feedback"]) == FeedbackPayload.__required_keys__
                    for group in payload["groups"]:
                        assert set(group) == GroupPayload.__required_keys__
                        assert set(group["feedback"]) == FeedbackPayload.__required_keys__
                    for question in payload["questions"].values():
                        assert set(question) == QuestionPayload.__required_keys__
