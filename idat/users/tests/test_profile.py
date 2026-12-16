from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from django.urls import reverse

from idat.users.models import Affiliation
from idat.users.tests.factories import UserFactory

if TYPE_CHECKING:
    from django.test import Client

    from idat.users.models import User

pytestmark = pytest.mark.django_db

PROFILE_URL = reverse("users:detail")
LIST_URL = reverse("users:affiliations")
ADD_URL = reverse("users:affiliation_add")


@pytest.fixture
def signed_in(client: Client, user: User) -> Client:
    client.force_login(user)
    return client


def profile_data(**changes: str) -> dict[str, str]:
    return {
        "first_name": "Jana",
        "last_name": "Doe",
        "orcid": "0000-0002-1825-0097",
        "personal_email": "jana@example.com",
        "location": "Berlin, Germany",
    } | changes


class TestProfile:
    def test_saves(self, signed_in: Client, user: User):
        response = signed_in.post(PROFILE_URL, profile_data())
        assert response.status_code == HTTPStatus.FOUND
        assert response.url == PROFILE_URL
        user.refresh_from_db()
        assert user.get_full_name() == "Jana Doe"
        assert user.orcid == "0000-0002-1825-0097"
        assert user.personal_email == "jana@example.com"
        assert user.location == "Berlin, Germany"

    def test_invalid_form_leaves_the_header_alone(self, signed_in: Client, user: User):
        response = signed_in.post(
            PROFILE_URL, profile_data(first_name="Unsaved", orcid="nope")
        )
        assert "orcid" in response.context["form"].errors
        assert response.context["user"].first_name == user.first_name


class TestAffiliations:
    def test_add_and_edit(self, signed_in: Client, user: User):
        data = {"organisation": "Weizenbaum Institute", "role": "Postdoc"}
        response = signed_in.post(ADD_URL, data)
        assert response.url == LIST_URL
        affiliation = user.affiliations.get()
        assert affiliation.is_primary

        url = reverse("users:affiliation_edit", args=[affiliation.pk])
        signed_in.post(url, data | {"location": "Berlin"})
        affiliation.refresh_from_db()
        assert affiliation.location == "Berlin"
        assert "Weizenbaum Institute" in signed_in.get(LIST_URL).content.decode()

    def test_make_primary_and_remove(self, signed_in: Client, user: User):
        first = Affiliation.objects.create(user=user, organisation="First")
        second = Affiliation.objects.create(user=user, organisation="Second")
        remove_first = reverse("users:affiliation_remove", args=[first.pk])

        signed_in.post(remove_first)  # not while it is primary
        assert user.primary_affiliation == first
        signed_in.post(reverse("users:affiliation_make_primary", args=[second.pk]))
        assert user.primary_affiliation == second
        signed_in.post(remove_first)
        assert user.affiliations.get() == second

    @pytest.mark.parametrize("action", ["edit", "make_primary", "remove"])
    def test_not_for_other_users(self, signed_in: Client, action: str):
        other = Affiliation.objects.create(
            user=UserFactory.create(), organisation="Theirs"
        )
        url = reverse(f"users:affiliation_{action}", args=[other.pk])
        response = signed_in.post(url, {"organisation": "Mine"})
        assert response.status_code == HTTPStatus.NOT_FOUND
        other.refresh_from_db()
        assert other.organisation == "Theirs"
