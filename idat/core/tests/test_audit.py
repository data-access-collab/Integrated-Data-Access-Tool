from __future__ import annotations

import csv
from http import HTTPStatus
from io import StringIO
from typing import ClassVar

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from auditlog.models import LogEntry
from django.contrib import admin
from django.http import Http404
from django.test import RequestFactory
from django.urls import path, reverse

from idat.core.audit import IdatAuditlogMixin, OwnerAccessLogMixin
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


# --- IdatAuditlogMixin ----------------------------------------------------------
# A test admin site with one admin using the mixin; the tests below use this
# module as their URLconf (pytest.mark.urls).


class EmailAddressAuditlogAdmin(IdatAuditlogMixin, admin.ModelAdmin):
    auditlog_field_filters: ClassVar = {"primary": ("Only primary", ("primary",))}


audit_site = admin.AdminSite(name="admin")
audit_site.register(EmailAddress, EmailAddressAuditlogAdmin)
urlpatterns = [path("admin/", audit_site.urls)]


@pytest.fixture
def _admin_has_mfa(admin_user) -> None:
    """StaffSecurityMiddleware only lets staff with a second factor into the admin."""
    Authenticator.objects.create(
        user=admin_user, type=Authenticator.Type.TOTP, data={"secret": "test"}
    )


@pytest.fixture
def address() -> EmailAddress:
    """An address with four entries: created, verified, made primary, an access."""
    address = EmailAddress.objects.create(
        user=UserFactory.create(), email="history@example.test"
    )
    address.verified = True
    address.save()
    address.primary = True
    address.save()
    LogEntry.objects.log_create(address, action=LogEntry.Action.ACCESS, force_log=True)
    return address


def history(client, address: EmailAddress, **params):
    url = reverse("admin:account_emailaddress_auditlog", args=[address.pk])
    return client.get(url, params)


def entries(address: EmailAddress) -> list[LogEntry]:
    return list(LogEntry.objects.get_for_object(address))


@pytest.mark.urls(__name__)
@pytest.mark.usefixtures("_admin_has_mfa")
class TestIdatAuditlogMixin:
    def test_lists_all_entries(self, admin_client, address) -> None:
        response = history(admin_client, address)

        assert response.status_code == HTTPStatus.OK
        assert response.context["log_entries"].paginator.count == len(entries(address))

    def test_field_filter_keeps_entries_that_changed_a_field(
        self, admin_client, address
    ) -> None:
        response = history(admin_client, address, only="primary")

        shown = list(response.context["log_entries"])
        # the creation (every field) and the primary change; not the verification
        # or the access
        assert len(shown) == 2
        assert all("primary" in entry.changes_dict for entry in shown)
        assert response.context["active_filter"] == "primary"

    def test_unknown_filter_shows_all(self, admin_client, address) -> None:
        response = history(admin_client, address, only="nope")

        assert response.context["active_filter"] is None
        assert response.context["log_entries"].paginator.count == len(entries(address))

    def test_unknown_object_is_404(self, admin_user) -> None:
        # called directly: the site's 404 page needs the project's URLconf
        request = RequestFactory().get("/")
        request.user = admin_user
        model_admin = EmailAddressAuditlogAdmin(EmailAddress, audit_site)

        with pytest.raises(Http404):
            model_admin.auditlog_history_view(request, "0")

    def test_change_form_links_to_the_audit_log(self, admin_client, address) -> None:
        url = reverse("admin:account_emailaddress_change", args=[address.pk])
        response = admin_client.get(url)

        assert response.status_code == HTTPStatus.OK
        auditlog_url = reverse("admin:account_emailaddress_auditlog", args=[address.pk])
        assert auditlog_url in response.content.decode()


@pytest.mark.urls(__name__)
@pytest.mark.usefixtures("_admin_has_mfa")
class TestIdatAuditlogCsv:
    @staticmethod
    def rows(response) -> list[dict]:
        return list(csv.DictReader(StringIO(response.content.decode())))

    def test_downloads_one_row_per_changed_field(self, admin_client, address) -> None:
        response = history(admin_client, address, format="csv")

        assert response["Content-Type"].startswith("text/csv")
        assert (
            f'filename="emailaddress-{address.pk}_audit-log_'
            in response["Content-Disposition"]
        )
        rows = self.rows(response)
        # an entry without field changes (the access) gets one row
        assert len(rows) == sum(
            max(1, len(entry.changes_dict)) for entry in entries(address)
        )
        primary = next(
            row
            for row in rows
            if row["Action"] == "update" and row["Field"].lower() == "primary"
        )
        assert (primary["Old value"], primary["New value"]) == ("False", "True")

    def test_field_filter_keeps_only_its_fields(self, admin_client, address) -> None:
        response = history(admin_client, address, only="primary", format="csv")

        assert {row["Field"].lower() for row in self.rows(response)} == {"primary"}
