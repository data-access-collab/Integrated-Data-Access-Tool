from __future__ import annotations

import pytest

from idat.core.icons import get_icon
from idat.dsa40_applications.models import AccessApplication, CaseEvent, Communication
from idat.dsa40_applications.templatetags.case_ui import (
    _FALLBACK_ICON,
    _MESSAGE_ICON,
    _STATE_ICON,
    event_icon,
    event_title,
)
from idat.dsa40_applications.tests.factories import AccessCaseFactory
from idat.vlopse.tests.factories import VlopseFactory

State = AccessApplication.State
Received = Communication.ReceivedType
Sent = Communication.SentType


@pytest.mark.parametrize(
    "icon", [*_STATE_ICON.values(), *_MESSAGE_ICON.values(), _FALLBACK_ICON]
)
def test_icons_exist(icon):
    get_icon(icon.icon)  # raises UnknownIconError, like <c-icon> would


def test_every_message_type_has_its_own_icon():
    assert set(_MESSAGE_ICON) == {*Received.values, *Sent.values}


@pytest.mark.parametrize(
    ("direction", "message_type", "label"),
    [
        ("SENT", Sent.SUBMISSION, "Sent to the platform"),
        ("RECEIVED", Received.SUBMISSION_CONFIRMATION, "Received from the platform"),
        ("SENT", Sent.INQUIRY, "Sent to the platform"),
    ],
)
def test_a_message_gets_the_icon_of_its_type_not_its_state(
    direction, message_type, label
):
    event = CaseEvent(state=State.PENDING)
    event.communication = Communication(
        message_direction=direction, message_type=message_type
    )

    assert event_icon(event) == _MESSAGE_ICON[message_type]._replace(label=label)


def test_an_event_without_message_gets_the_icon_of_its_state():
    event = CaseEvent(state=State.DRAFT)

    assert event_icon(event) == _STATE_ICON[State.DRAFT]._replace(label="Draft")


@pytest.mark.django_db
class TestEventTitle:
    def application(self):
        case = AccessCaseFactory(vlopse=VlopseFactory(name="Test platform"))
        AccessApplication.objects.create(access_case=case)
        return AccessApplication.objects.create(access_case=case)  # v2

    def test_a_draft_names_the_version_it_created(self):
        application = self.application()
        event = CaseEvent(
            access_case=application.access_case,
            access_application=application,
            state=State.DRAFT,
        )

        assert event_title(event) == "Application v2 generated"

    def test_a_submission_names_the_version_and_the_platform(self):
        application = self.application()
        event = CaseEvent(
            access_case=application.access_case,
            access_application=application,
            state=State.PENDING,
        )
        event.communication = Communication(
            message_direction="SENT", message_type=Sent.SUBMISSION
        )

        assert event_title(event) == "Submitted application v2 to Test platform"

    def test_a_message_is_titled_with_its_type(self):
        application = self.application()
        event = CaseEvent(
            access_case=application.access_case,
            access_application=application,
            state=State.PENDING,
        )
        event.communication = Communication(
            message_direction="SENT", message_type=Sent.INQUIRY
        )

        assert event_title(event) == Sent.INQUIRY.label

    def test_an_event_without_application_shows_its_state(self):
        event = CaseEvent(state=State.ACCEPTED)

        assert event_title(event) == State.ACCEPTED.label
