"""The help panel's components render a tip as the mapping editor previews it: help
markup, a linked source line, and the logo of a platform-scoped card."""

from __future__ import annotations

from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(template: str, **context) -> str:
    return Template(CottonCompiler().process(template)).render(Context(context))


def test_card_renders_markup_source_link_and_logo():
    html = render(
        '<c-help.insight-card tone="neutral" eyebrow="What\'s required" '
        ':source="source" :url="url" logo="logo-tiktok" markup>'
        "{{ body|help_markup }}</c-help.insight-card>",
        body="**Only** research.\n\n- one\n- two",
        source="Source: Art. 40(12) DSA",
        url="https://eur-lex.europa.eu/eli/reg/2022/2065/oj",
    )

    assert "<strong>Only</strong>" in html
    assert "<ul><li>one</li><li>two</li></ul>" in html
    assert '<div class="help-text' in html  # no <ul> inside a <p>
    assert 'href="https://eur-lex.europa.eu/eli/reg/2022/2065/oj"' in html
    assert ">Source: Art. 40(12) DSA<" in html
    assert 'target="_blank"' in html
    assert 'fill="currentColor"' in html  # the logo (filled icon)


def test_card_without_source_or_known_logo_renders_neither():
    html = render('<c-help.insight-card body="Plain" logo="logo-removed" />')

    assert '<p class="type-body-md text-primary">Plain</p>' in html
    assert "href" not in html
    assert 'fill="currentColor"' not in html


def test_source_without_url_is_plain_text_and_url_alone_is_its_own_text():
    assert "href" not in render('<c-help.source source="DSA 40 FAQ" />')
    html = render('<c-help.source url="https://example.org/faq" />')
    assert '>https://example.org/faq<span class="sr-only">' in html


def test_accordion_renders_source_under_the_answer():
    html = render(
        '<c-help.accordion title="How?" source="FAQ" url="https://example.org">'
        "Answer</c-help.accordion>"
    )

    assert html.index("Answer") < html.index('href="https://example.org"')
