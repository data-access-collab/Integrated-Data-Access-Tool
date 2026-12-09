from __future__ import annotations

from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
    DSAAnswer,
    VersionedUploadedFile,
    VLOPSEAnswer,
)
from idat.dsa40_applications.tests.factories import (
    AccessApplicationFactory,
    AccessCaseFactory,
    DSAAnswerFactory,
    ResearchProjectFactory,
    VLOPSEAnswerFactory,
)
from idat.dsa40_form_handler.models import InputType
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.users.tests.factories import UserFactory
from idat.vlopse.tests.factories import VlopseFactory

pytestmark = pytest.mark.django_db


class TestAccessCase:
    def test_latest_application_is_none_without_application(self):
        case = AccessCaseFactory.create()

        assert case.latest_application is None

    def test_latest_application_is_the_cases_application(self):
        case = AccessCaseFactory.create()
        application = AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.create(access_case=AccessCaseFactory())

        assert case.latest_application == application

    def test_latest_application_is_the_most_recently_created(self):
        case = AccessCaseFactory.create()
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
        case = AccessCaseFactory.create()

        assert not case.events.exists()

    def test_current_state_is_none_without_events(self):
        case = AccessCaseFactory.create()

        assert case.current_state is None

    def test_current_state_is_the_event_with_the_latest_date(self):
        case = AccessCaseFactory.create()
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
        case = AccessCaseFactory.create()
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
        case = AccessCaseFactory.create()
        AccessApplication.objects.create(access_case=case)  # logs its draft event
        CaseEvent.objects.create(
            access_case=AccessCaseFactory(),
            state=AccessApplication.State.ACCEPTED,
            event_date=timezone.localdate() + timedelta(days=1),
        )

        assert case.current_state.state == AccessApplication.State.DRAFT

    def test_active_application_is_the_newest_out_of_draft(self):
        case = AccessCaseFactory.create()
        first = AccessApplication.objects.create(access_case=case)
        first.state = AccessApplication.State.PENDING
        first.save()
        AccessApplication.objects.create(access_case=case)  # v2, a draft

        assert case.active_application == first
        assert case.latest_application.version == 2

    def test_active_application_is_the_newest_while_all_are_drafts(self):
        case = AccessCaseFactory.create()
        AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)

        assert case.active_application == second

    def test_active_application_is_none_without_application(self):
        assert AccessCaseFactory.create().active_application is None

    def test_case_state_follows_the_active_application(self):
        case = AccessCaseFactory.create()
        assert case.case_state == AccessCase.State.DRAFT

        application = AccessApplication.objects.create(access_case=case)
        application.state = AccessApplication.State.PENDING
        application.save()

        assert case.case_state == AccessCase.State.OPEN

    def test_a_newer_draft_does_not_change_case_state(self):
        case = AccessCaseFactory.create()
        application = AccessApplication.objects.create(access_case=case)
        application.state = AccessApplication.State.ACCEPTED
        application.save()

        AccessApplication.objects.create(access_case=case)  # v2, a draft

        assert case.case_state == AccessCase.State.DECIDED

    def test_an_independent_state_set_on_the_case_wins(self):
        case = AccessCaseFactory.create(state=AccessCase.State.DATA_RECEIVED)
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
        case = AccessCaseFactory.create()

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
        case = AccessCaseFactory.create()
        AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.create(access_case=case).delete()

        third = AccessApplication.objects.create(access_case=case)

        assert third.version == 3

    def test_numbers_are_not_reused_after_deleting_every_version(self):
        case = AccessCaseFactory.create()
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
        case = AccessCaseFactory.create()
        first = AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)
        assert not first.is_superseded  # v2 is only a draft

        second.state = AccessApplication.State.PENDING
        second.save()

        assert first.is_superseded
        assert not second.is_superseded


class AnswersTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory.create()
        cls.project = ResearchProjectFactory.create(owner=cls.user)
        cls.case = AccessCaseFactory.create(project=cls.project)
        cls.application = AccessApplicationFactory.create(access_case=cls.case)
        cls.dsa_question = DsaQuestionFactory.create(key="test-email")
        cls.dsa_file_question = DsaQuestionFactory.create(
            key="test-cv", input_type=InputType.FILE_UPLOAD
        )
        cls.vlopse = VlopseFactory.create()

        cls.vlopse_question = VlopseQuestionFactory.create(
            key="mastodon-email", vlopse=cls.vlopse
        )
        cls.vlopse_file_quesiton = VlopseQuestionFactory.create(
            key="mastodon-cv", input_type=InputType.FILE_UPLOAD, vlopse=cls.vlopse
        )


class AnswerCreationTests(AnswersTest):
    def test_create_dsa_answer_for_project(self):
        DSAAnswer.objects.create(project=self.project, question=self.dsa_question)

    def test_create_vlopse_answer_for_project_fails(self):
        with self.assertRaises(TypeError):
            VLOPSEAnswer.objects.create(
                project=self.project,
                question=self.vlopse_question,
            )

    def test_create_dsa_answer_for_application_fails(self):
        with self.assertRaises(ValueError):
            VLOPSEAnswer.objects.create(
                application=self.application,
                question=self.dsa_question,
            )

    def test_unique_project_answer_key_per_project(self):
        DSAAnswerFactory.create(project=self.project, question=self.dsa_question)
        with self.assertRaises(IntegrityError):
            DSAAnswerFactory.create(project=self.project, question=self.dsa_question)

    def test_multiple_vlopse_answers_per_project(self):
        answer = VLOPSEAnswerFactory.create(
            application=self.application, question=self.vlopse_question
        )

        case_b = AccessCaseFactory.create()
        application_b = AccessApplicationFactory.create(access_case=case_b)
        VLOPSEAnswerFactory.create(application=application_b, question=answer.question)

    def test_list_documents_for_project_lists_most_recent_only(self):
        pass


class AccessCaseTest(TestCase):
    def test_platform_only_once_per_case_in_project(self):
        case = AccessCaseFactory.create()

        with self.assertRaises(IntegrityError):
            AccessCaseFactory.create(vlopse=case.vlopse, project=case.project)


class AccessingValueFromAnswersLooksNiceTest(AnswersTest):
    def test_dsa_question_with_file_answer(self):
        dsa_question = DsaQuestionFactory.create(
            key="uploaded file", input_type=InputType.FILE_UPLOAD
        )
        first = VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
            version=1,
        )
        file_answer = DSAAnswer.objects.create(
            question=dsa_question, project=self.project, file=first
        )
        assert file_answer.value == first

    def test_dsa_question_with_normal_answer(self):
        dsa_question = DsaQuestionFactory.create(
            key="Whats up", input_type=InputType.TEXT
        )
        answer = DSAAnswer.objects.create(
            question=dsa_question,
            project=self.project,
            _value="That's fun!",
        )
        assert answer.value == "That's fun!"

    def test_answer_for_file_is_optional(self):
        VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
            version=1,
        )

    def test_file_version_is_optional(self):
        VersionedUploadedFile.objects.create(creator=self.user, project=self.project)

    def test_file_requires_project(self):
        with self.assertRaises(IntegrityError):
            VersionedUploadedFile.objects.create(
                creator=self.user,
                version=1,
            )

    def test_multiple_answer_can_share_a_file(self):
        file = VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
            version=1,
        )
        dsa_answer = DSAAnswer.objects.create(
            question=self.dsa_file_question, project=self.project, file=file
        )
        vlopse_answer = VLOPSEAnswer.objects.create(
            question=self.vlopse_file_quesiton,
            application=self.application,
            file=file,
        )
        assert vlopse_answer.file.id == dsa_answer.file.id
        assert VersionedUploadedFile.objects.count() == 1

    def test_get_versions(self):
        first = VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
            version=1,
        )
        file_answer = DSAAnswer.objects.create(
            question=self.dsa_file_question, project=self.project, file=first
        )
        assert file_answer.file.version == 1
        second = VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
            version=2,
        )
        file_answer.file = second
        file_answer.save()
        assert file_answer.file.version == 2

    def test_updating_file_version_does_not_influence_source(self):
        v1 = VersionedUploadedFile.objects.create(
            name="a.pdf", creator=self.user, project=self.project
        )
        dsa = DSAAnswer.objects.create(
            question=self.dsa_file_question, project=self.project, file=v1
        )
        vlopse = VLOPSEAnswer.objects.create(
            question=self.vlopse_file_quesiton, application=self.application, file=v1
        )
        v2 = VersionedUploadedFile.objects.create(
            name="a.pdf", creator=self.user, project=self.project
        )
        vlopse.file = v2
        vlopse.save()
        dsa.refresh_from_db()
        assert dsa.value == v1
        assert dsa.is_outdated
        assert not vlopse.is_outdated

    def test_reanswering_file_question_appends_version(self):
        first = VersionedUploadedFile.objects.create(
            creator=self.user,
            project=self.project,
        )
        answer = DSAAnswer.objects.create(
            question=self.dsa_file_question, project=self.project, file=first
        )
        second = VersionedUploadedFile.objects.create(
            name=first.name, creator=self.user, project=self.project
        )
        answer.file = second
        assert answer.value == second
        assert answer.value.version == 2

    def test_get_latest_document_version(self):
        first = VersionedUploadedFile.objects.create(
            name="Curriculum_Vitae",
            creator=self.user,
            project=self.project,
        )
        answer = DSAAnswer.objects.create(
            question=self.dsa_file_question, project=self.project, file=first
        )
        second = VersionedUploadedFile.objects.create(
            name="Curriculum_Vitae",
            creator=self.user,
            project=self.project,
        )
        answer.file = second
        versioned_file = answer.value
        assert isinstance(versioned_file, VersionedUploadedFile)
        assert versioned_file.name == "Curriculum_Vitae"
        assert versioned_file.version == 2
        assert versioned_file.versions.count() == 2
        oldest = versioned_file.versions.last()
        assert oldest.version == 1
        assert oldest.latest.version == 2
