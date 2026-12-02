from __future__ import annotations

import pytest

from idat.legal.rendering import (
    SECTION_HEADING,
    SUBSECTION_HEADING,
    build_page,
    render_markdown,
    split_headings,
)
from idat.legal.tests.factories import LegalDocumentVersionFactory


def test_split_headings() -> None:
    body = (
        "Intro text.\n\n### What data?\n- Name\n- E-mail\n\n### How long? ###\nA year."
    )
    intro, subsections = split_headings(body, SUBSECTION_HEADING)
    assert intro.strip() == "Intro text."
    assert subsections == [
        ("What data?", "- Name\n- E-mail"),
        ("How long?", "A year."),
    ]


def test_heading_levels_dont_mix() -> None:
    intro, subsections = split_headings("## Section\n#### Neither", SUBSECTION_HEADING)
    assert subsections == []
    assert "Section" in intro
    intro, sections = split_headings("### Subsection\n# Title", SECTION_HEADING)
    assert sections == []
    assert "Subsection" in intro


def test_render_markdown_strips_unsafe_html() -> None:
    html = render_markdown(
        "Hi <script>alert(1)</script> [x](javascript:alert(1)) "
        '<img src=x onerror="alert(1)"> [ok](https://example.org)'
    )
    assert "<script" not in html
    assert "javascript:" not in html
    assert "<img" not in html
    assert 'href="https://example.org"' in html
    assert 'rel="noopener noreferrer"' in html


@pytest.mark.django_db
def test_page_numbers_sections_and_subsections() -> None:
    version = LegalDocumentVersionFactory.create(
        body=(
            "Before the first section.\n\n"
            "## At a glance\nWho we are.\n\n"
            "## Your account\n### What data?\n- Name\n\n### How long?\nA year.\n\n"
            "## Contact\n### Controller\nUs"
        )
    )

    page = build_page(version)

    assert "Before the first section." in page.intro
    glance, account, contact = page.sections
    assert [s.title for s in page.sections] == [
        "1. At a glance",
        "2. Your account",
        "3. Contact",
    ]
    assert [s.anchor for s in page.sections] == ["section-1", "section-2", "section-3"]
    assert "Who we are." in glance.intro
    assert glance.subsections == []
    assert [s.title for s in account.subsections] == ["2.1 What data?", "2.2 How long?"]
    assert [s.anchor for s in account.subsections] == ["section-2-1", "section-2-2"]
    assert "<li>Name</li>" in account.subsections[0].text
    assert [s.title for s in contact.subsections] == ["3.1 Controller"]


@pytest.mark.django_db
def test_page_without_sections() -> None:
    page = build_page(LegalDocumentVersionFactory.create(body="Provider: us."))
    assert page.sections == []
    assert "Provider: us." in page.intro
