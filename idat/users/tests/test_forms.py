"""Module for all Form Tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.utils.translation import gettext_lazy as _

from idat.legal.models import LegalDocument, TermsAcceptance
from idat.legal.tests.factories import LegalDocumentVersionFactory
from idat.users.adapters import AccountAdapter
from idat.users.forms import UserAdminCreationForm, UserSignupForm
from idat.users.models import User

if TYPE_CHECKING:
    from idat.legal.models import LegalDocumentVersion

PASSWORD = "a-long-test-passphrase-for-signup"


class TestUserAdminCreationForm:
    """
    Test class for all tests related to the UserAdminCreationForm
    """

    def test_email_validation_error_msg(self, user: User):
        """
        Tests UserAdminCreation Form's unique validator functions correctly by testing:
            1) A new user with an existing e-mail cannot be added.
            2) Only 1 error is raised by the UserCreation Form
            3) The desired error message is raised
        """

        # The user already exists,
        # hence cannot be created.
        form = UserAdminCreationForm(
            {
                "email": user.email,
                "password1": user.password,
                "password2": user.password,
            },
        )

        assert not form.is_valid()
        assert len(form.errors) == 1
        assert "email" in form.errors
        expected = _("This e-mail address is already registered.")
        assert form.errors["email"][0] == expected


@pytest.mark.django_db
class TestUserSignupForm:
    def signup_form(self, **data) -> UserSignupForm:
        return UserSignupForm(
            data={
                "first_name": "Jana",
                "last_name": "Doe",
                "email": "jana@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                **data,
            }
        )

    def test_ticked_box_records_the_shown_terms_version(
        self, rf, terms: LegalDocumentVersion
    ) -> None:
        form = self.signup_form(terms="on", terms_version=terms.pk)
        assert form.is_valid(), form.errors

        user = AccountAdapter().save_user(rf.post("/"), User(), form)

        [acceptance] = TermsAcceptance.objects.filter(user=user)
        assert acceptance.version == terms

    def test_unticked_box_is_invalid(self, terms: LegalDocumentVersion) -> None:
        form = self.signup_form(terms_version=terms.pk)
        assert not form.is_valid()
        assert "terms" in form.errors

    def test_no_terms_in_effect_is_invalid(self) -> None:
        form = self.signup_form(terms="on")
        assert not form.is_valid()
        assert "terms" in form.errors

    def test_terms_changed_since_the_page_loaded_is_invalid(
        self, terms: LegalDocumentVersion
    ) -> None:
        newer = LegalDocumentVersionFactory.create(
            document=LegalDocument.objects.get(kind=LegalDocument.Kind.TERMS)
        )
        newer.publish()

        form = self.signup_form(terms="on", terms_version=terms.pk)

        assert not form.is_valid()
        assert "terms" in form.errors
