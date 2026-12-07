from __future__ import annotations

import datetime

import pytest
from django.test import TestCase
from django.utils import timezone

from idat.dsa40_applications.models import AccessApplication, AccessCase, Communication
from idat.dsa40_applications.service import create_research_project, log_communication
from idat.dsa40_applications.tests.factories import AccessCaseFactory
from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_wizard.state import WizardState
from idat.users.tests.factories import UserFactory
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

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


class CreateAccessApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        cls.user = UserFactory.create()
        cls.mastodon = VlopseFactory.create(name="Mastodon")
        cls.tiktok = VlopseFactory.create(name="TikTok")
        DsaQuestionFactory.create(key="email", input_type=InputType.TEXT, config=None)
        DsaQuestionFactory.create(key="title", input_type=InputType.TEXT, config=None)
        VlopseQuestionFactory.create(
            key="mastodon-email",
            input_type=InputType.TEXT,
            config=None,
            vlopse=cls.mastodon,
        )

    def state(self, **kwargs) -> WizardState:
        return WizardState(
            wizard_id="draft-1",
            vlopses=[self.mastodon.pk, self.tiktok.pk],
            answers=kwargs.get(
                "answers",
                {
                    "email": "a@x.org",
                    "title": "wizard",
                    "mastodon-email": "mastodon@x.org",
                },
            ),
        )

    @pytest.mark.skip(reason="Not implemented yet")
    def test_stores_platforms_answered_questions_overrides(self):
        project = create_research_project(
            self.user,
            self.state(),
        )
        assert project.owner == self.user
        assert [
            p.vlopse.name for p in project.access_cases.order_by("vlopse__name")
        ] == ["Mastodon", "TikTok"]

        shared = {a.question.key: a.value for a in project.answers.all()}
        assert shared == {"email": "a@x.org", "title": "wizard"}

        mastodon_application = project.access_cases.get(
            vlopse=self.mastodon
        ).applications.get()
        mastodon_answers = {
            answer.question.key: answer.value for answer in mastodon_application.answers
        }
        assert mastodon_answers == {
            "mastodon-email": "mastodon@x.org",
            "mastodon-title": "wizard",
        }
