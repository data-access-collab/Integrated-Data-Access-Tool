from __future__ import annotations

from http import HTTPStatus

import pytest
from allauth.mfa.models import Authenticator
from django.urls import reverse
from django.utils import timezone

from idat.legal.models import DELETE_WINDOW, LegalDocumentVersion
from idat.legal.tests.factories import LegalDocumentVersionFactory

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:legal_legaldocumentversion_changelist"


@pytest.fixture(autouse=True)
def _admin_has_mfa(admin_user) -> None:
    """StaffSecurityMiddleware keeps staff without a second factor out of the admin."""
    Authenticator.objects.create(
        user=admin_user, type=Authenticator.Type.TOTP, data={"secret": "test"}
    )


def test_publish_action_publishes_drafts_only(admin_client) -> None:
    draft = LegalDocumentVersionFactory.create()
    already = LegalDocumentVersionFactory.create()
    already.publish()

    response = admin_client.post(
        reverse(CHANGELIST),
        {"action": "publish", "_selected_action": [draft.pk, already.pk]},
    )

    assert response.status_code == HTTPStatus.FOUND
    draft.refresh_from_db()
    assert draft.is_published


def test_duplicate_action_opens_the_new_draft(admin_client) -> None:
    version = LegalDocumentVersionFactory.create(body="## Your account")
    version.publish()

    response = admin_client.post(
        reverse(CHANGELIST), {"action": "duplicate", "_selected_action": [version.pk]}
    )

    copy = LegalDocumentVersion.objects.get(number=version.number + 1)
    assert response.url == reverse(
        "admin:legal_legaldocumentversion_change", args=[copy.pk]
    )
    assert copy.body == "## Your account"


def test_admin_deletes_only_what_can_be_deleted(admin_client) -> None:
    recent = LegalDocumentVersionFactory.create()
    recent.publish()
    old = LegalDocumentVersionFactory.create()
    old.publish()
    LegalDocumentVersion.objects.filter(pk=old.pk).update(
        published_at=timezone.now() - DELETE_WINDOW
    )

    def delete(version: LegalDocumentVersion) -> int:
        url = reverse("admin:legal_legaldocumentversion_delete", args=[version.pk])
        return admin_client.post(url, {"post": "yes"}).status_code

    assert delete(old) == HTTPStatus.FORBIDDEN
    assert delete(recent) == HTTPStatus.FOUND  # deleted, back to the list
    assert list(LegalDocumentVersion.objects.all()) == [old]


def test_draft_change_page_and_bulk_delete_is_gone(admin_client) -> None:
    draft = LegalDocumentVersionFactory.create()
    url = reverse("admin:legal_legaldocumentversion_change", args=[draft.pk])
    assert admin_client.get(url).status_code == HTTPStatus.OK

    response = admin_client.get(reverse(CHANGELIST))
    assert "delete_selected" not in response.content.decode()
