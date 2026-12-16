from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from idat.vlopse.models import (
    Vlopse,
    validate_application_link,
    validate_icon_name,
)


def test_validate_icon_name_accepts_existing_icon():
    validate_icon_name("check")


def test_validate_icon_name_rejects_unknown_icon():
    with pytest.raises(ValidationError):
        validate_icon_name("no-such-icon")


@pytest.mark.parametrize(
    "link", ["https://example.invalid/apply", "dsa@example.invalid"]
)
def test_validate_application_link_accepts_url_and_email(link: str):
    validate_application_link(link)


def test_validate_application_link_rejects_other_text():
    with pytest.raises(ValidationError):
        validate_application_link("write to our DSA team")


@pytest.mark.parametrize(
    ("link", "url"),
    [
        ("https://example.invalid/apply", "https://example.invalid/apply"),
        ("dsa@example.invalid", "mailto:dsa@example.invalid"),
        ("", ""),
    ],
)
def test_application_url(link: str, url: str):
    assert Vlopse(application_link=link).application_url == url
