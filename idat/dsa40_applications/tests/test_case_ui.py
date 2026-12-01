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


@pytest.mark.parametrize(
    ("direction", "message_type", "expected", "label"),
    [
        # a message keeping the state: the icon and name of its direction
        (
            "RECEIVED",
            Received.OTHER,
            _MESSAGE_ICON["RECEIVED"],
            "Received from the platform",
        ),
        ("SENT", Sent.INQUIRY, _MESSAGE_ICON["SENT"], "Sent to the platform"),
        # a message changing the state, or no message: those of its state
        ("SENT", Sent.INFO_RESPONSE, _STATE_ICON[State.SUBMITTED], "Submitted"),
        (None, None, _STATE_ICON[State.SUBMITTED], "Submitted"),
    ],
    ids=["received, keeps state", "sent, keeps state", "changes state", "no message"],
)
def test_event_icon_picks_the_direction_or_the_state(
    direction, message_type, expected, label
):
    event = CaseEvent(state=State.SUBMITTED)
    if direction:
        event.communication = Communication(
            message_direction=direction, message_type=message_type
        )

    assert event_icon(event) == expected._replace(label=label)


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
            state=State.SUBMITTED,
        )

        assert event_title(event) == "Submitted application v2 to Test platform"

    def test_a_message_is_titled_with_its_type(self):
        application = self.application()
        event = CaseEvent(
            access_case=application.access_case,
            access_application=application,
            state=State.SUBMITTED,
        )
        event.communication = Communication(
            message_direction="SENT", message_type=Sent.INQUIRY
        )

        assert event_title(event) == Sent.INQUIRY.label

    def test_an_event_without_application_shows_its_state(self):
        event = CaseEvent(state=State.ACCEPTED)

        assert event_title(event) == State.ACCEPTED.label
