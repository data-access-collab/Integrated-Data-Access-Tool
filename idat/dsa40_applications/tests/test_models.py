from __future__ import annotations

from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)
from idat.dsa40_applications.tests.factories import AccessCaseFactory

pytestmark = pytest.mark.django_db


class TestAccessCase:
    def test_latest_application_is_none_without_application(self):
        case = AccessCaseFactory()

        assert case.latest_application is None

    def test_latest_application_is_the_cases_application(self):
        case = AccessCaseFactory()
        application = AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.create(access_case=AccessCaseFactory())

        assert case.latest_application == application

    def test_latest_application_is_the_most_recently_created(self):
        case = AccessCaseFactory()
        now = timezone.now()
        older = AccessApplication.objects.create(access_case=case)
        newer = AccessApplication.objects.create(access_case=case)
        # created_at is auto_now_add, so set it explicitly to make the order unambiguous
        AccessApplication.objects.filter(pk=older.pk).update(created_at=now)
        AccessApplication.objects.filter(pk=newer.pk).update(
            created_at=now + timedelta(days=1)
        )

        assert case.latest_application == newer

    def test_new_case_has_no_events(self):
        case = AccessCaseFactory()

        assert not case.events.exists()

    def test_current_state_is_none_without_events(self):
        case = AccessCaseFactory()

        assert case.current_state is None

    def test_current_state_is_the_event_with_the_latest_date(self):
        case = AccessCaseFactory()
        today = timezone.localdate()
        submitted = CaseEvent.objects.create(
            access_case=case,
            state=AccessApplication.State.PENDING,
            event_date=today + timedelta(days=1),
        )
        CaseEvent.objects.create(
            access_case=case,
            state=AccessApplication.State.WITHDRAWN,
            event_date=today - timedelta(days=1),
        )

        assert case.current_state == submitted

    def test_events_of_the_same_day_keep_the_order_they_were_logged_in(self):
        case = AccessCaseFactory()
        first = CaseEvent.objects.create(
            access_case=case, state=AccessApplication.State.PENDING
        )
        second = CaseEvent.objects.create(
            access_case=case, state=AccessApplication.State.REQUIRES_RESPONSE
        )

        assert first.event_date == second.event_date
        assert list(case.events.all()) == [first, second]
        assert case.current_state == second

    def test_current_state_ignores_events_of_other_cases(self):
        case = AccessCaseFactory()
        AccessApplication.objects.create(access_case=case)  # logs its draft event
        CaseEvent.objects.create(
            access_case=AccessCaseFactory(),
            state=AccessApplication.State.ACCEPTED,
            event_date=timezone.localdate() + timedelta(days=1),
        )

        assert case.current_state.state == AccessApplication.State.DRAFT

    def test_active_application_is_the_newest_out_of_draft(self):
        case = AccessCaseFactory()
        first = AccessApplication.objects.create(access_case=case)
        first.state = AccessApplication.State.PENDING
        first.save()
        AccessApplication.objects.create(access_case=case)  # v2, a draft

        assert case.active_application == first
        assert case.latest_application.version == 2

    def test_active_application_is_the_newest_while_all_are_drafts(self):
        case = AccessCaseFactory()
        AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)

        assert case.active_application == second

    def test_active_application_is_none_without_application(self):
        assert AccessCaseFactory().active_application is None

    def test_case_state_follows_the_active_application(self):
        case = AccessCaseFactory()
        assert case.case_state == AccessCase.State.DRAFT

        application = AccessApplication.objects.create(access_case=case)
        application.state = AccessApplication.State.PENDING
        application.save()

        assert case.case_state == AccessCase.State.OPEN

    def test_a_newer_draft_does_not_change_case_state(self):
        case = AccessCaseFactory()
        application = AccessApplication.objects.create(access_case=case)
        application.state = AccessApplication.State.ACCEPTED
        application.save()

        AccessApplication.objects.create(access_case=case)  # v2, a draft

        assert case.case_state == AccessCase.State.DECIDED

    def test_an_independent_state_set_on_the_case_wins(self):
        case = AccessCaseFactory(state=AccessCase.State.DATA_RECEIVED)
        AccessApplication.objects.create(access_case=case)

        assert case.case_state == AccessCase.State.DATA_RECEIVED


class TestCommunication:
    def test_type_must_match_the_direction(self):
        event = CaseEvent.objects.create(access_case=AccessCaseFactory())

        with pytest.raises(IntegrityError):
            Communication.objects.create(
                event=event,
                message_direction=Communication.MessageDirection.SENT,
                message_type=Communication.ReceivedType.GRANT,
            )

    def test_changes_state_follows_the_message_type(self):
        grant = Communication(message_type=Communication.ReceivedType.GRANT)
        inquiry = Communication(message_type=Communication.SentType.INQUIRY)

        assert grant.changes_state
        assert not inquiry.changes_state


class TestAccessApplication:
    def test_every_new_version_logs_a_draft_event_linked_to_it(self):
        case = AccessCaseFactory()

        first = AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)

        events = case.events.order_by("pk")
        assert [(e.state, e.access_application) for e in events] == [
            (AccessApplication.State.DRAFT, first),
            (AccessApplication.State.DRAFT, second),
        ]

    def test_saving_an_existing_application_adds_no_event(self):
        application = AccessApplication.objects.create(access_case=AccessCaseFactory())

        application.save()

        assert application.access_case.events.count() == 1

    def test_new_versions_get_the_next_number_of_their_case(self):
        case = AccessCaseFactory()
        other = AccessApplication.objects.create(access_case=AccessCaseFactory())

        first = AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)

        assert (first.version, second.version, other.version) == (1, 2, 1)

    def test_numbers_are_not_reused_after_deleting_the_newest(self):
        case = AccessCaseFactory()
        AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.create(access_case=case).delete()

        third = AccessApplication.objects.create(access_case=case)

        assert third.version == 3

    def test_numbers_are_not_reused_after_deleting_every_version(self):
        case = AccessCaseFactory()
        first, second = (
            AccessApplication.objects.create(access_case=case) for _ in range(2)
        )
        first.delete()
        second.delete()

        third = AccessApplication.objects.create(access_case=case)

        assert third.version == 3

    def test_saving_keeps_the_version(self):
        application = AccessApplication.objects.create(access_case=AccessCaseFactory())

        application.save()
        application.refresh_from_db()

        assert application.version == 1

    def test_a_version_is_unique_per_case(self):
        application = AccessApplication.objects.create(access_case=AccessCaseFactory())

        # bulk_create skips save(), which would pick the next number
        with pytest.raises(IntegrityError):
            AccessApplication.objects.bulk_create(
                [AccessApplication(access_case=application.access_case, version=1)]
            )

    def test_is_superseded_once_a_newer_version_is_out_of_draft(self):
        case = AccessCaseFactory()
        first = AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)
        assert not first.is_superseded  # v2 is only a draft

        second.state = AccessApplication.State.PENDING
        second.save()

        assert first.is_superseded
        assert not second.is_superseded
