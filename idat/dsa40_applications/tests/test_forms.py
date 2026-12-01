from __future__ import annotations

from typing import ClassVar

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from idat.core.forms.widgets import TileRadioSelect
from idat.core.icons import get_icon
from idat.dsa40_applications.forms import CommunicationForm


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


class TestCommunicationForm:
    DATA: ClassVar = {
        "message_direction": "RECEIVED",
        "received_type": "RECEIVED_OTHER",
        "event_date": "2026-10-31",
    }

    def test_requires_a_message_or_an_upload(self):
        form = CommunicationForm(self.DATA)

        assert not form.is_valid()
        assert list(form.errors) == ["message"]

    def test_an_upload_is_enough(self):
        upload = SimpleUploadedFile("reply.eml", b"From: platform")

        form = CommunicationForm(self.DATA, {"upload": upload})

        assert form.is_valid(), form.errors

    def test_a_message_is_enough(self):
        form = CommunicationForm({**self.DATA, "message": "Our reply"})

        assert form.is_valid(), form.errors

    def test_no_message_is_accepted_when_withheld(self):
        form = CommunicationForm({**self.DATA, "message_withheld": "on"})

        assert form.is_valid(), form.errors
        assert form.cleaned_data["message_withheld"]

    def test_a_given_message_is_never_withheld(self):
        # the checkbox is hidden once there is a message, but may still be ticked
        form = CommunicationForm(
            {**self.DATA, "message": "Our reply", "message_withheld": "on"}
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
        self, direction, type_field, message_type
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
            }
        )

        assert form.is_valid(), form.errors
        assert form.cleaned_data["message_type"] == message_type

    @pytest.mark.parametrize(
        ("direction", "type_field"),
        [("RECEIVED", "received_type"), ("SENT", "sent_type")],
    )
    def test_requires_the_type_of_the_chosen_direction(self, direction, type_field):
        form = CommunicationForm(
            {
                **self.DATA,
                "message_direction": direction,
                "received_type": "",
                "message": "…",
            }
        )

        assert not form.is_valid()
        assert list(form.errors) == [type_field]

    def test_state_changing_type_needs_an_application(self):
        form = CommunicationForm(
            {**self.DATA, "received_type": "RECEIVED_GRANT", "message": "…"},
            has_application=False,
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
            has_application=False,
        )

        assert form.is_valid(), form.errors
