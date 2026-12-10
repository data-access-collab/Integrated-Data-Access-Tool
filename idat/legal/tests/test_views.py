from __future__ import annotations

import datetime as dt
from http import HTTPStatus

import pytest
from django.urls import reverse
from django.utils import timezone

from idat.legal.models import LegalDocument
from idat.legal.tests.factories import LegalDocumentVersionFactory
from idat.legal.views import version_state
from idat.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()
KIND = LegalDocument.Kind.PRIVACY


def published(effective_date: dt.date):
    version = LegalDocumentVersionFactory.create(effective_date=effective_date)
    version.publish()
    return version


class TestDocumentView:
    def test_404_without_a_version_in_effect(self, client) -> None:
        LegalDocumentVersionFactory.create()  # draft only
        response = client.get(reverse("legal:document", args=[KIND]))
        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_shows_the_version_in_effect(self, client) -> None:
        published(TODAY - dt.timedelta(days=10))
        current = published(TODAY)
        published(TODAY + dt.timedelta(days=10))

        response = client.get(reverse("legal:document", args=[KIND]))

        assert response.status_code == HTTPStatus.OK
        assert response.context["version"] == current
        assert response.context["state"] == "current"

    def test_unknown_kind_is_404(self, client) -> None:
        response = client.get(reverse("legal:document", args=["cookies"]))
        assert response.status_code == HTTPStatus.NOT_FOUND


class TestVersionView:
    def test_draft_preview_is_for_staff_only(self, client) -> None:
        draft = LegalDocumentVersionFactory.create()
        url = draft.get_absolute_url()

        assert client.get(url).status_code == HTTPStatus.NOT_FOUND

        client.force_login(UserFactory.create())
        assert client.get(url).status_code == HTTPStatus.NOT_FOUND

        client.force_login(UserFactory.create(is_staff=True))
        response = client.get(url)
        assert response.status_code == HTTPStatus.OK
        assert response.context["state"] == "draft"

    def test_version_states(self) -> None:
        old = published(TODAY - dt.timedelta(days=10))
        current = published(TODAY)
        upcoming = published(TODAY + dt.timedelta(days=10))
        draft = LegalDocumentVersionFactory.create()

        assert version_state(old, current) == "superseded"
        assert version_state(current, current) == "current"
        assert version_state(upcoming, current) == "upcoming"
        assert version_state(draft, current) == "draft"


class TestHistoryView:
    def test_lists_published_versions_newest_first(self, client) -> None:
        old = published(TODAY - dt.timedelta(days=10))
        current = published(TODAY)
        LegalDocumentVersionFactory.create()  # draft: not listed

        response = client.get(reverse("legal:history", args=[KIND]))

        assert response.status_code == HTTPStatus.OK
        assert response.context["rows"] == [(current, "current"), (old, "superseded")]
