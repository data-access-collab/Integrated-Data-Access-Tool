from __future__ import annotations

import pytest

from idat.core.icons import get_icon
from idat.dsa40_applications.models import AccessApplication, CaseEvent, Communication
from idat.dsa40_applications.states import CASE_STATE_OF, CaseState
from idat.dsa40_applications.templatetags.case_ui import (
    _CASE_STATE_TONE,
    _CHIP_STATUS,
    _DECIDED_TONE,
    _FALLBACK_ICON,
    _MESSAGE_ICON,
    _STATE_ICON,
    case_tone,
    chip_status,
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


def test_a_message_gets_the_icon_of_its_type_not_its_state():
    event = CaseEvent(state=State.PENDING)
    event.communication = communication = Communication(
        message_direction="SENT", message_type=Sent.SUBMISSION
    )

    assert event_icon(event) == _MESSAGE_ICON[Sent.SUBMISSION]._replace(
        label=communication.get_message_direction_display()
    )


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


def test_every_case_state_but_decided_has_a_tone():
    assert set(_CASE_STATE_TONE) == set(CaseState) - {CaseState.DECIDED}


def test_every_decided_application_state_has_a_tone():
    decided = {s for s, case in CASE_STATE_OF.items() if case == CaseState.DECIDED}
    assert set(_DECIDED_TONE) == decided


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("application_state", "tone"),
    [
        # Decided: the tone depends on the application
        (State.ACCEPTED, "success"),
        (State.REJECTED, "danger"),
        # Any other case state has its own tone
        (State.PENDING, "info"),
    ],
)
def test_the_case_tone(application_state, tone):
    case = AccessCaseFactory()
    application = AccessApplication.objects.create(access_case=case)
    application.state = application_state
    application.save()

    assert case_tone(case) == tone


def test_every_application_state_has_a_chip_status():
    assert set(_CHIP_STATUS) == set(State)


@pytest.mark.django_db
def test_the_chip_shows_the_current_application():
    case = AccessCaseFactory()
    assert chip_status(case) == "draft"

    application = AccessApplication.objects.create(access_case=case)
    application.state = State.REQUIRES_RESPONSE
    application.save()

    assert chip_status(case) == "clarification-requested"
