"""Turns a version's Markdown body into what the legal page template shows: the text
before the first section, then numbered sections and their numbered subsections."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import markdown
import nh3
from django.utils.safestring import SafeString, mark_safe

if TYPE_CHECKING:
    from idat.legal.models import LegalDocumentVersion

# What the rendered text may contain; everything else is stripped (tags) or escaped.
ALLOWED_TAGS = {
    *("p", "br", "ul", "ol", "li", "a", "strong", "em", "code"),
    *("table", "thead", "tbody", "tr", "th", "td"),
}
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}}

# A "## Heading" line starts a section, a "### Heading" line a subsection in it.
SECTION_HEADING = re.compile(r"^##[ \t]+(.+?)[ \t#]*$", re.MULTILINE)
SUBSECTION_HEADING = re.compile(r"^###[ \t]+(.+?)[ \t#]*$", re.MULTILINE)


def render_markdown(text: str) -> SafeString:
    """Markdown → sanitized HTML (paragraphs, lists, tables, links, emphasis)."""
    html = markdown.markdown(text, extensions=["sane_lists", "tables"])
    clean = nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
    )
    return mark_safe(clean)  # noqa: S308 (sanitized by nh3)


@dataclass(frozen=True)
class Subsection:
    anchor: str  # "section-2-1"
    title: str  # "2.1 What data do we process?"
    text: SafeString


@dataclass(frozen=True)
class Section:
    anchor: str  # "section-2"
    number: int
    title: str  # "2. Your account"
    intro: str = ""  # SafeString: text before the first subsection
    subsections: list[Subsection] = field(default_factory=list)


def split_headings(
    text: str, heading: re.Pattern[str]
) -> tuple[str, list[tuple[str, str]]]:
    """The text before the first heading, and (heading, text) per heading."""
    parts = heading.split(text)
    # [before, heading 1, text 1, heading 2, text 2, …]
    before, rest = parts[0], parts[1:]
    return before, [
        (rest[i].strip(), rest[i + 1].strip()) for i in range(0, len(rest), 2)
    ]


@dataclass(frozen=True)
class Page:
    intro: str  # SafeString: text before the first section
    sections: list[Section]


def build_page(version: LegalDocumentVersion) -> Page:
    """Numbers the '## ' sections from 1 and their '### ' subsections from n.1."""
    intro, sections = split_headings(version.body, SECTION_HEADING)
    built = []
    for number, (title, text) in enumerate(sections, start=1):
        section_intro, subsections = split_headings(text, SUBSECTION_HEADING)
        built.append(
            Section(
                anchor=f"section-{number}",
                number=number,
                title=f"{number}. {title}",
                intro=render_markdown(section_intro),
                subsections=[
                    Subsection(
                        anchor=f"section-{number}-{index}",
                        title=f"{number}.{index} {heading}",
                        text=render_markdown(subsection_text),
                    )
                    for index, (heading, subsection_text) in enumerate(
                        subsections, start=1
                    )
                ],
            )
        )
    return Page(intro=render_markdown(intro), sections=built)
