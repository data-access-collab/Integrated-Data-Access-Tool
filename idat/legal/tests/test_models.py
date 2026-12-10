from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from idat.legal.models import (
    DELETE_WINDOW,
    LegalDocument,
    LegalDocumentVersion,
    PublishedVersionError,
    TermsAcceptance,
)
from idat.legal.services import accept_terms, current_terms
from idat.legal.tests.factories import LegalDocumentVersionFactory

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()


def published(**kwargs) -> LegalDocumentVersion:
    version = LegalDocumentVersionFactory.create(**kwargs)
    version.publish()
    return version


def published_ago(age: dt.timedelta) -> LegalDocumentVersion:
    """A version published `age` ago."""
    version = published()
    version.published_at = timezone.now() - age
    version.save()
    return version


class TestLegalDocument:
    def test_current_version_is_newest_in_effect(self) -> None:
        document = LegalDocument.objects.get(kind=LegalDocument.Kind.PRIVACY)
        assert document.current_version() is None

        old = published(effective_date=TODAY - dt.timedelta(days=30))
        current = published(effective_date=TODAY - dt.timedelta(days=1))
        published(effective_date=TODAY + dt.timedelta(days=7))  # upcoming
        LegalDocumentVersionFactory.create()  # draft

        assert document.current_version() == current
        assert old != current


class TestLegalDocumentVersion:
    def test_numbers_count_up_per_document(self) -> None:
        first = LegalDocumentVersionFactory.create()
        second = LegalDocumentVersionFactory.create()
        terms = LegalDocumentVersionFactory.create(
            document=LegalDocument.objects.get(kind=LegalDocument.Kind.TERMS)
        )
        assert (first.number, second.number, terms.number) == (1, 2, 1)

    def test_publish_defaults_effective_date_to_today(self) -> None:
        version = published()
        assert version.is_published
        assert version.effective_date == TODAY
        assert version.published_at is not None

    def test_published_stays_editable_but_publishes_once(self) -> None:
        version = published()

        version.body = "Fixed a typo"
        version.save()
        version.refresh_from_db()
        assert version.body == "Fixed a typo"
        with pytest.raises(PublishedVersionError):
            version.publish()

    def test_draft_can_be_deleted(self) -> None:
        draft = LegalDocumentVersionFactory.create()
        assert draft.can_be_deleted
        draft.delete()

    def test_published_can_be_deleted_within_a_day(self) -> None:
        version = published_ago(DELETE_WINDOW - dt.timedelta(minutes=1))
        assert version.can_be_deleted
        version.delete()
        assert not LegalDocumentVersion.objects.filter(pk=version.pk).exists()

    def test_published_cant_be_deleted_after_a_day(self) -> None:
        version = published_ago(DELETE_WINDOW)
        assert not version.can_be_deleted
        with pytest.raises(PublishedVersionError):
            version.delete()

    def test_accepted_cant_be_deleted(self, user) -> None:
        version = published()
        TermsAcceptance.objects.create(user=user, version=version)
        assert not version.can_be_deleted
        with pytest.raises(PublishedVersionError):
            version.delete()

    def test_duplicate_copies_the_text_into_a_new_draft(self) -> None:
        version = LegalDocumentVersionFactory.create(
            lead="What this page is for.", body="## Your account\n### What data?\nName"
        )
        version.publish()

        copy = version.duplicate()

        assert copy.number == version.number + 1
        assert not copy.is_published
        assert copy.effective_date is None
        assert copy.change_summary == ""
        assert (copy.lead, copy.body) == (version.lead, version.body)


class TestTermsAcceptance:
    def test_current_terms_is_the_version_in_effect(self) -> None:
        assert current_terms() is None  # no terms in effect yet

        terms = LegalDocument.objects.get(kind=LegalDocument.Kind.TERMS)
        version = published(document=terms)
        LegalDocumentVersionFactory.create(document=terms)  # newer draft
        published()  # privacy policy

        assert current_terms() == version

    def test_accept_terms_records_once(self, user) -> None:
        version = published(
            document=LegalDocument.objects.get(kind=LegalDocument.Kind.TERMS)
        )
        acceptance = accept_terms(user, version)
        assert acceptance.version == version
        assert accept_terms(user, version) == acceptance
