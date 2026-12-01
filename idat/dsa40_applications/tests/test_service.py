from __future__ import annotations

import datetime

import pytest
from django.utils import timezone

from idat.dsa40_applications.models import AccessApplication, Communication
from idat.dsa40_applications.service import log_communication
from idat.dsa40_applications.tests.factories import AccessCaseFactory

pytestmark = pytest.mark.django_db

State = AccessApplication.State
Received = Communication.ReceivedType
Sent = Communication.SentType


@pytest.fixture
def case():
    case = AccessCaseFactory.create()
    AccessApplication.objects.create(access_case=case)  # logs its draft event
    return case


def log(case, message_type, direction="RECEIVED", **kwargs):
    return log_communication(
        case,
        event_date=kwargs.pop("event_date", timezone.localdate()),
        message_direction=direction,
        message_type=message_type,
        **kwargs,
    )


class TestLogCommunication:
    def test_logs_the_event_with_its_message(self, case):
        event = log(
            case,
            Received.INFO_REQUEST,
            message="Where is the data stored?",
            note="Answer by Friday",
        )

        assert event.note == "Answer by Friday"
        assert event.communication.message == "Where is the data stored?"
        assert event.communication.message_direction == "RECEIVED"
        assert event.communication.message_type == Received.INFO_REQUEST
        assert case.current_state == event

    def test_records_a_withheld_message(self, case):
        event = log(case, Received.OTHER, message_withheld=True)

        assert event.communication.message_withheld
        assert event.communication.message == ""

    @pytest.mark.parametrize(
        ("direction", "message_type", "state"),
        [
            ("RECEIVED", Received.SUBMISSION_CONFIRMATION, State.PENDING),
            ("RECEIVED", Received.INFO_REQUEST, State.REQUIRES_RESPONSE),
            ("RECEIVED", Received.REJECTION, State.REJECTED),
            ("RECEIVED", Received.GRANT, State.ACCEPTED),
            ("SENT", Sent.SUBMISSION, State.PENDING),
            ("SENT", Sent.INFO_RESPONSE, State.PENDING),
            ("SENT", Sent.WITHDRAWAL, State.WITHDRAWN),
        ],
    )
    def test_state_changing_type_sets_the_state_for_the_application(
        self, case, direction, message_type, state
    ):
        event = log(case, message_type, direction)

        assert event.state == state
        assert event.access_application == case.current_application

    @pytest.mark.parametrize(
        ("direction", "message_type"),
        [
            ("RECEIVED", Received.OTHER),
            ("SENT", Sent.INQUIRY),
            ("SENT", Sent.OTHER),
        ],
    )
    def test_other_types_keep_the_state_for_the_application(
        self, case, direction, message_type
    ):
        log(case, Received.INFO_REQUEST)

        event = log(case, message_type, direction)

        assert event.state == State.REQUIRES_RESPONSE
        assert event.access_application == case.current_application

    @pytest.mark.parametrize(
        ("direction", "message_type", "state"),
        [
            ("RECEIVED", Received.SUBMISSION_CONFIRMATION, State.PENDING),
            ("RECEIVED", Received.INFO_REQUEST, State.REQUIRES_RESPONSE),
            ("RECEIVED", Received.REJECTION, State.REJECTED),
            ("RECEIVED", Received.GRANT, State.ACCEPTED),
            ("SENT", Sent.SUBMISSION, State.PENDING),
            ("SENT", Sent.INFO_RESPONSE, State.PENDING),
            ("SENT", Sent.WITHDRAWAL, State.WITHDRAWN),
        ],
    )
    def test_state_changing_type_syncs_the_application_state(
        self, case, direction, message_type, state
    ):
        log(case, message_type, direction)

        assert case.current_application.state == state

    def test_other_types_leave_the_application_state_alone(self, case):
        log(case, Received.INFO_REQUEST)

        log(case, Sent.INQUIRY, "SENT")

        assert case.current_application.state == State.REQUIRES_RESPONSE

    def test_state_changing_type_links_the_newest_application(self, case):
        newest = AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.filter(pk=newest.pk).update(
            created_at=timezone.now() + datetime.timedelta(seconds=1)
        )

        event = log(case, Received.SUBMISSION_CONFIRMATION)

        assert event.access_application == newest

    def test_logs_the_event_on_the_given_day(self, case):
        day = timezone.localdate() - datetime.timedelta(days=3)

        event = log(case, Sent.INQUIRY, "SENT", event_date=day)

        assert event.event_date == day

    def test_message_keeping_the_state_needs_no_application(self):
        case = AccessCaseFactory.create()

        event = log(case, Sent.INQUIRY, "SENT")

        assert event.state == State.DRAFT
        assert event.access_application is None

    def test_state_changing_type_needs_an_application(self):
        case = AccessCaseFactory.create()

        with pytest.raises(ValueError, match="needs an application"):
            log(case, Received.GRANT)

        assert not case.events.exists()
