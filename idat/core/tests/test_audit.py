from __future__ import annotations

import pytest
from allauth.account.models import EmailAddress
from auditlog.models import LogEntry
from django.contrib import admin
from django.test import RequestFactory

from idat.core.audit import OwnerAccessLogMixin
from idat.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


class EmailAddressAdmin(OwnerAccessLogMixin, admin.ModelAdmin):
    """Any model with a path to an owner works; an e-mail address has its user."""

    owner_lookup = "user"


class TestOwnerAccessLogMixin:
    def get_object(self, user, object_id: str) -> EmailAddress | None:
        request = RequestFactory().get("/admin/account/emailaddress/")
        request.user = user
        model_admin = EmailAddressAdmin(EmailAddress, admin.site)
        return model_admin.get_object(request, object_id)

    def access_entries(self) -> list[LogEntry]:
        return list(LogEntry.objects.filter(action=LogEntry.Action.ACCESS))

    def test_opening_someone_elses_object_is_logged(self) -> None:
        address = EmailAddress.objects.create(
            user=UserFactory.create(), email="owner@example.test"
        )
        staff = UserFactory.create(is_staff=True)

        assert self.get_object(staff, str(address.pk)) == address

        (entry,) = self.access_entries()
        assert entry.object_pk == str(address.pk)
        assert entry.additional_data["owner"] == address.user_id
        assert entry.additional_data["path"] == "/admin/account/emailaddress/"

    def test_opening_your_own_object_is_not_logged(self) -> None:
        staff = UserFactory.create(is_staff=True)
        address = EmailAddress.objects.create(user=staff, email="staff@example.test")

        self.get_object(staff, str(address.pk))

        assert self.access_entries() == []

    def test_unknown_object_is_not_logged(self) -> None:
        staff = UserFactory.create(is_staff=True)

        assert self.get_object(staff, "999999") is None
        assert self.access_entries() == []
