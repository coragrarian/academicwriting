"""Verify completion and navigation in the live course with Chromium."""

import json
from pathlib import Path

import pytest
from browser_support import respond
from playwright.sync_api import Page, expect

from agrarian_builder.model import Document

pytestmark = [pytest.mark.browser, pytest.mark.course]


def test_every_course_exercise_can_complete(
    page: Page, live_site: tuple[str, Path], live_documents: list[Document]
) -> None:
    site, documents = live_site, live_documents
    # The first module can have no exercises, so open its overview before reading progress.
    page.goto(f"{site[0]}/{documents[0].slug}/index.html")
    has_exercises = [any(section.exercises for section in doc.sections) for doc in documents]
    for document in documents:
        for section in document.sections:
            for exercise in section.exercises:
                path = f"{document.slug}/{section.slug}/{exercise.slug}/index.html"
                page.goto(f"{site[0]}/{path}")
                expect(page.locator("#exercise-form")).to_have_attribute(
                    "data-exercise-initialised", "true"
                )
                key = json.loads(page.locator("#answer-key").text_content())
                respond(page, key)
                page.locator("button[type=submit]").click()
                expect(page.locator("[data-current-status]")).to_have_text("Completed")
        total = sum(len(section.exercises) for section in document.sections)
        progress = page.locator(f'[data-progress-module="{document.slug}"]')
        expect(progress).to_have_text(f"{total}/{total}")
    page.locator(".nav-home").click()
    if any(has_exercises):
        expect(page.locator("[data-home-entry]")).to_have_text("Review the course")
        expect(page.locator("[data-home-entry]")).to_have_attribute("href", "#course")
    assert page.locator(".contents-progress-status").all_text_contents() == [
        "Completed" if has_exercise else "Not started" for has_exercise in has_exercises
    ]


def test_every_sequential_course_page_forward_and_backward(
    page: Page, live_site: tuple[str, Path], live_documents: list[Document]
) -> None:
    site, documents = live_site, live_documents
    sequence = []
    for document in documents:
        module = f"/{document.slug}"
        sequence.append(f"{module}/index.html")
        for section in document.sections:
            subsection = f"{module}/{section.slug}"
            sequence.append(f"{subsection}/index.html")
            sequence.extend(
                f"{subsection}/{exercise.slug}/index.html" for exercise in section.exercises
            )
    home = f"{site[0]}/index.html"
    page.goto(site[0] + sequence[0])
    visited = []
    while page.url != home:
        current = page.url.removeprefix(site[0])
        assert current not in visited, f"Repeated sequential page: {current}"
        visited.append(current)
        expect(page.locator('.course-panel [aria-current="page"]')).to_have_count(1)
        forward = page.locator('.page-navigation a[rel="next"], [data-course-terminal]')
        expect(forward).to_have_count(1)
        target = forward.evaluate("node => node.href")
        if current == sequence[-1]:
            expect(forward).to_have_text("Back to contents")
            expect(page.locator('.page-navigation a[rel="next"]')).to_have_count(0)
            assert target == home
        forward.click()
        expect(page).to_have_url(target)
    assert visited == sequence
    expect(page.locator('.page-navigation a[rel="next"]')).to_have_count(0)
    expect(page.locator(".course-panel, [data-site-navigation]")).to_have_count(0)

    page.goto(site[0] + sequence[-1])
    backwards = []
    while page.url != home:
        current = page.url.removeprefix(site[0])
        assert current not in backwards, f"Repeated Previous page: {current}"
        backwards.append(current)
        previous = page.locator('.page-navigation a[rel="prev"]')
        target = previous.evaluate("node => node.href")
        previous.click()
        expect(page).to_have_url(target)
    assert backwards == list(reversed(sequence))
