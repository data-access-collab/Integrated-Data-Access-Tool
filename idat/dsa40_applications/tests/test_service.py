from __future__ import annotations

import datetime

import pytest
from auditlog.models import LogEntry
from django.utils import timezone

from idat.dsa40_applications.models import AccessApplication, AccessCase, Communication
from idat.dsa40_applications.service import (
    apply_sharing_settings_to_project,
    log_communication,
)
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

    def test_state_changing_type_sets_the_state_of_event_and_application(self, case):
        event = log(case, Received.GRANT)

        assert event.state == State.ACCEPTED
        assert event.access_application == case.latest_application
        assert case.latest_application.state == State.ACCEPTED

    def test_other_types_keep_the_state_of_event_and_application(self, case):
        log(case, Received.INFO_REQUEST)

        event = log(case, Sent.INQUIRY, "SENT")

        assert event.state == State.REQUIRES_RESPONSE
        assert event.access_application == case.latest_application
        assert case.latest_application.state == State.REQUIRES_RESPONSE

    def test_an_unexpected_message_is_logged_all_the_same(self, case):
        log(case, Sent.SUBMISSION, "SENT")
        log(case, Sent.WITHDRAWAL, "SENT")

        event = log(case, Received.GRANT)

        assert event.state == State.ACCEPTED
        assert case.latest_application.state == State.ACCEPTED

    def test_a_message_concerns_the_active_version_while_a_newer_is_a_draft(self, case):
        log(case, Sent.SUBMISSION, "SENT")
        first = case.latest_application
        AccessApplication.objects.create(access_case=case)  # v2, a draft

        event = log(case, Received.GRANT)

        first.refresh_from_db()
        assert event.access_application == first
        assert first.state == State.ACCEPTED
        assert case.latest_application.state == State.DRAFT

    def test_a_submission_sends_the_newest_draft_by_default(self, case):
        log(case, Sent.SUBMISSION, "SENT")
        second = AccessApplication.objects.create(access_case=case)

        event = log(case, Sent.SUBMISSION, "SENT")

        second.refresh_from_db()
        assert event.access_application == second
        assert second.state == State.PENDING

    def test_a_late_message_for_an_older_version_keeps_the_case_state(self, case):
        first = case.latest_application
        log(case, Sent.SUBMISSION, "SENT")
        AccessApplication.objects.create(access_case=case)
        log(case, Sent.SUBMISSION, "SENT")  # v2 is now the active version

        event = log(case, Received.REJECTION, application=first)

        first.refresh_from_db()
        assert event.access_application == first
        assert first.state == State.REJECTED
        assert case.case_state == AccessCase.State.OPEN

    def test_a_version_of_another_case_is_refused(self, case):
        other = AccessApplication.objects.create(access_case=AccessCaseFactory())

        with pytest.raises(ValueError, match="another case"):
            log(case, Received.GRANT, application=other)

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


class TestApplySharingSettingsToProject:
    def test_copies_settings_to_other_cases_with_an_audit_entry(self) -> None:
        case = AccessCaseFactory.create(allow_citation=True)
        siblings = AccessCaseFactory.create_batch(2, project=case.project)
        LogEntry.objects.all().delete()

        assert apply_sharing_settings_to_project(case) == len(siblings)

        for sibling in siblings:
            sibling.refresh_from_db()
            assert sibling.allow_citation
            assert (
                LogEntry.objects.get_for_object(sibling)
                .filter(action=LogEntry.Action.UPDATE)
                .exists()
            )
        assert not LogEntry.objects.get_for_object(case).exists()

    def test_only_case_updates_nothing(self) -> None:
        assert apply_sharing_settings_to_project(AccessCaseFactory.create()) == 0
