from __future__ import annotations

from typing import ClassVar

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from idat.core.forms.widgets import TileRadioSelect
from idat.core.icons import get_icon
from idat.dsa40_applications.forms import CommunicationForm
from idat.dsa40_applications.models import AccessApplication
from idat.dsa40_applications.tests.factories import AccessCaseFactory


@pytest.mark.parametrize(
    "icon",
    [
        icon
        for field in CommunicationForm.base_fields.values()
        if isinstance(field.widget, TileRadioSelect)
        for icon in field.widget.icons.values()
    ],
)
def test_tile_icons_exist(icon):
    get_icon(icon)  # raises UnknownIconError, like <c-icon> would


@pytest.fixture
def case():
    case = AccessCaseFactory()
    AccessApplication.objects.create(access_case=case)
    return case


@pytest.mark.django_db
class TestCommunicationForm:
    DATA: ClassVar = {
        "message_direction": "RECEIVED",
        "received_type": "RECEIVED_OTHER",
        "event_date": "2026-10-31",
    }

    def test_requires_a_message_or_an_upload(self, case):
        form = CommunicationForm(self.DATA, case=case)

        assert not form.is_valid()
        assert list(form.errors) == ["message"]

    def test_an_upload_is_enough(self, case):
        upload = SimpleUploadedFile("reply.eml", b"From: platform")

        form = CommunicationForm(self.DATA, {"upload": upload}, case=case)

        assert form.is_valid(), form.errors

    def test_a_message_is_enough(self, case):
        form = CommunicationForm({**self.DATA, "message": "Our reply"}, case=case)

        assert form.is_valid(), form.errors

    def test_no_message_is_accepted_when_withheld(self, case):
        form = CommunicationForm({**self.DATA, "message_withheld": "on"}, case=case)

        assert form.is_valid(), form.errors
        assert form.cleaned_data["message_withheld"]

    def test_a_given_message_is_never_withheld(self, case):
        # the checkbox is hidden once there is a message, but may still be ticked
        form = CommunicationForm(
            {**self.DATA, "message": "Our reply", "message_withheld": "on"}, case=case
        )

        assert form.is_valid(), form.errors
        assert not form.cleaned_data["message_withheld"]

    @pytest.mark.parametrize(
        ("direction", "type_field", "message_type"),
        [
            ("RECEIVED", "received_type", "RECEIVED_GRANT"),
            ("SENT", "sent_type", "SENT_INQUIRY"),
        ],
    )
    def test_cleans_the_type_of_the_chosen_direction(
        self, case, direction, type_field, message_type
    ):
        form = CommunicationForm(
            {
                **self.DATA,
                "message_direction": direction,
                type_field: message_type,
                # a type left over from switching the direction: ignored
                "received_type" if direction == "SENT" else "sent_type": (
                    "RECEIVED_GRANT" if direction == "SENT" else "SENT_INQUIRY"
                ),
                "message": "…",
            },
            case=case,
        )

        assert form.is_valid(), form.errors
        assert form.cleaned_data["message_type"] == message_type

    @pytest.mark.parametrize(
        ("direction", "type_field"),
        [("RECEIVED", "received_type"), ("SENT", "sent_type")],
    )
    def test_requires_the_type_of_the_chosen_direction(
        self, case, direction, type_field
    ):
        form = CommunicationForm(
            {
                **self.DATA,
                "message_direction": direction,
                "received_type": "",
                "message": "…",
            },
            case=case,
        )

        assert not form.is_valid()
        assert list(form.errors) == [type_field]

    def test_state_changing_type_needs_an_application(self):
        form = CommunicationForm(
            {**self.DATA, "received_type": "RECEIVED_GRANT", "message": "…"},
            case=AccessCaseFactory(),
        )

        assert not form.is_valid()
        assert list(form.errors) == ["received_type"]

    def test_other_types_need_no_application(self):
        form = CommunicationForm(
            {
                **self.DATA,
                "message_direction": "SENT",
                "sent_type": "SENT_INQUIRY",
                "message": "…",
            },
            case=AccessCaseFactory(),
        )

        assert form.is_valid(), form.errors

    def test_without_a_choice_the_version_follows_the_edge_type(self, case):
        newest_draft = AccessApplication.objects.create(access_case=case)
        case.applications.filter(version=1).update(state="PENDING")
        submission = {
            **self.DATA,
            "message_direction": "SENT",
            "sent_type": "SENT_SUBMISSION",
            "message": "…",
        }

        form = CommunicationForm(submission, case=case)

        assert form.is_valid(), form.errors
        assert form.cleaned_data["application"] == newest_draft

    def test_a_version_of_another_case_is_invalid(self, case):
        other = AccessApplication.objects.create(access_case=AccessCaseFactory())

        form = CommunicationForm(
            {**self.DATA, "message": "…", "application": other.pk}, case=case
        )

        assert not form.is_valid()
        assert list(form.errors) == ["application"]

    def test_the_dialog_gets_the_default_version_by_edge_type(self, case):
        active = case.latest_application
        active.state = "PENDING"
        active.save()
        draft = AccessApplication.objects.create(access_case=case)

        defaults = CommunicationForm(case=case).dialog_versions["defaults"]

        assert defaults == {"": str(active.pk), "SENT_SUBMISSION": str(draft.pk)}
