from __future__ import annotations

import datetime
import hashlib

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    Answer,
    Communication,
    ResearchProject,
)
from idat.dsa40_applications.service import (
    ApplicationFilesError,
    FileValidationError,
    create_research_project,
    log_communication,
    validate_uploaded_file,
)
from idat.dsa40_applications.states import CaseState
from idat.dsa40_applications.tests.factories import (
    AccessCaseFactory,
)
from idat.dsa40_form_handler.models import DSAQuestion
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_wizard.state import WizardState
from idat.users.tests.factories import UserFactory
from idat.vlopse.models import Vlopse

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


PLATFORM_CONFIGS = {
    "mastodon": {"mastodon-email": "email", "mastodon-title": "title"},
    "tiktok": {"tiktok-email": "email", "tiktok-title": "title", "tiktok-cv": "cv"},
}


PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%EOF\n"


def file_metadata(name: str = "cv.pdf", data: bytes = PDF_BYTES) -> dict:
    """Wizard metadata of a file as ClientFileField stores it"""
    return {
        "name": name,
        "size": len(data),
        "type": "application/pdf",
        "sha256": hashlib.sha256(data).hexdigest(),
    }


PDF_TYPES = (".pdf",)


def upload(name: str = "upload", data: bytes = PDF_BYTES) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type="application/octet-stream")


ANSWERS = {
    "email-inst": "a@x.org",
    "first-name": "Pirmin",
    "last-name": "Passugg",
    "prev-experience": "",
    "org-addr-country": "CH",
    "data-acc-start": "1999-01-01",
    "data-acc-end": "2022-01-01",
    "cv": file_metadata(),
}


class CreateAccessApplicationTests(TestCase):
    fixtures = ["mastodon", "myspace"]

    @classmethod
    def setUpTestData(cls):
        call_command("load_mappings", "mastodon")
        call_command("load_mappings", "myspace")
        cls.user = UserFactory.create()
        cls.mastodon = Vlopse.objects.get(name="mastodon")
        cls.myspace = Vlopse.objects.get(name="myspace")

    @classmethod
    def _default_answers(cls):
        return ANSWERS

    def state_user_and_files(self, **kwargs) -> dict:
        return {
            "state": WizardState(
                wizard_id="draft-1",
                vlopses=[self.mastodon.pk, self.myspace.pk],
                answers=kwargs.get("answers", self._default_answers()),
            ),
            "files": kwargs.get("files", {"cv": upload()}),
            "owner": self.user,
        }

    def _vlopse_answers(self, project: ResearchProject, vlopse: Vlopse) -> dict:
        return {
            answer.question.key: "FIXMEFILE"  # FIXME
            if answer.should_have_file_answer()
            else answer.value
            for answer in project.access_cases.get(vlopse=vlopse)
            .applications.get()
            .answers.all()
        }

    def test_project_creates_an_application_draft_for_each_vlopse(self):
        project = create_research_project(**self.state_user_and_files())
        assert project.owner == self.user
        assert [
            (p.vlopse.name, p.case_state)
            for p in project.access_cases.order_by("vlopse__name")
        ] == [("mastodon", CaseState.DRAFT), ("myspace", CaseState.DRAFT)]

    def test_store_shared_answers(self):
        project = create_research_project(**self.state_user_and_files())

        shared = {a.question.key: a.value for a in project.dsa_answers.all()}
        assert shared["email-inst"] == "a@x.org"
        assert shared["first-name"] == "Pirmin"
        assert shared["last-name"] == "Passugg"

    def test_store_transformed_answers_for_each(self):
        project = create_research_project(**self.state_user_and_files())
        mastodon_answers = self._vlopse_answers(project, self.mastodon)

        assert mastodon_answers == {
            "test1": "Pirmin Passugg",
            "test2": "a@x.org",
            "test3": "CHE",
            "test4": "1999-01-01",
            "test5": "2022-01-01",
            "test6": "FIXMEFILE",
            "test7": "",
        }

        myspace_answers = self._vlopse_answers(project, self.myspace)
        assert myspace_answers == {
            "Z1": "Pirmin Passugg",
            "Z2": "a@x.org",
            "Z3": "",
            "Z4": "FIXMEFILE",
        }

    def test_research_project_name_is_taken_from_dsa_question(self):
        answer = "Answer to the Ultimate Question of Life, the Universe, and Everything"
        answers = self._default_answers()
        answers["research-title"] = answer

        project = create_research_project(**self.state_user_and_files(answers=answers))
        assert project.title == answer

    def test_research_project_default_title_when_research_title_is_none(self):
        answers = self._default_answers()
        answers["research-title"] = None

        project = create_research_project(**self.state_user_and_files(answers=answers))
        assert project.title.startswith("Untitled project -")

    @pytest.mark.skip(reason="Needs clarification")
    def test_stores_platforms_answered_questions_overrides(self):
        project = create_research_project(
            **self.state_user_and_files(
                answers={
                    "email": "a@x.org",
                    "title": "wizard",
                    "mastodon-email": "mastodon@x.org",
                    "cv": file_metadata(),
                }
            )
        )

        shared = {a.question.key: a.value for a in project.answers.all()}
        assert shared["email"] == "a@x.org"
        assert shared["title"] == "wizard"
        assert shared["cv"].name == "cv.pdf"

        mastodon_answers = {
            answer.question.key: answer.value
            for answer in project.access_cases.get(vlopse=self.mastodon)
            .applications.get()
            .answers.all()
        }
        assert mastodon_answers == {
            "mastodon-email": "mastodon@x.org",
            "mastodon-title": "wizard",
        }
        myspace_answers = {
            answer.question.key: answer.value
            for answer in project.access_cases.get(vlopse=self.myspace)
            .applications.get()
            .answers.all()
        }
        assert myspace_answers == {
            "tiktok-email": "a@x.org",
            "tiktok-title": "wizard",
        }

    def test_missing_or_rejected_file_stores_nothing(self):
        for files in ({}, {"cv": upload(data=b"not a pdf")}):
            with self.subTest(files=list(files)):
                with self.assertRaises(ApplicationFilesError) as raised:
                    create_research_project(**self.state_user_and_files(files=files))

                self.assertEqual(list(raised.exception.errors), ["cv"])
                self.assertFalse(AccessApplication.objects.exists())
                self.assertFalse(Answer.objects.exists())

    def test_transformed_file_points_to_the_same_object(self):
        project = create_research_project(**self.state_user_and_files())
        myspace_application = project.access_cases.get(
            vlopse=self.myspace
        ).applications.get()
        assert project.files.count() == 1
        cv_upload = project.answers.get(question__key="cv").value
        myspace_cv = myspace_application.answers.get(question__key="Z4").value
        assert cv_upload == myspace_cv


class ValidateUploadedFileTests(TestCase):
    def test_accepts_a_file_matching_its_metadata(self):
        content = validate_uploaded_file(
            upload(),
            allowed_types=PDF_TYPES,
            max_size=1024,
            expected=file_metadata(),
        )

        self.assertEqual(content.metadata, file_metadata())
        self.assertEqual(content.data, PDF_BYTES)

    def test_rejects_invalid_files(self):
        cases = {
            "type not allowed": (upload("cv.docx"), {}, None),
            "empty": (upload("cv.pdf", b""), {}, None),
            "too large": (upload("cv.pdf"), {"max_size": 10}, None),
            "content isn't a PDF": (upload("cv.pdf", b"<html>"), {}, None),
            "other file than selected": (
                upload(),
                {},
                file_metadata(data=PDF_BYTES + b"changed"),
            ),
        }
        for case, (uploaded, kwargs, expected) in cases.items():
            with self.subTest(case), self.assertRaises(FileValidationError):
                validate_uploaded_file(
                    uploaded,
                    allowed_types=PDF_TYPES,
                    max_size=kwargs.get("max_size", 1024),
                    expected=expected,
                )

    def test_plain_text_is_accepted_unless_it_is_a_known_binary(self):
        validate_uploaded_file(
            upload("notes.txt", b"plain notes"), allowed_types=(".txt",), max_size=1024
        )
        with self.assertRaises(FileValidationError):
            validate_uploaded_file(
                upload("notes.txt"), allowed_types=(".txt",), max_size=1024
            )


# FIXME: copy paste form tests in wizard, share the setup somehow
class ServiceTests(TestCase):
    fixtures = ["mastodon", "myspace", "platform_specific_question"]

    @classmethod
    def setUpTestData(cls):
        call_command("load_mappings", "mastodon")
        call_command("load_mappings", "myspace")
        cls.mastodon = Vlopse.objects.get(name="mastodon")
        cls.myspace = Vlopse.objects.get(name="myspace")
        cls.user = UserFactory.create()
        cls.platform_specific = DSAQuestion.objects.get(key="test-access-mode")

    def questionnaire(self, *vlopses):
        pks = [v.pk for v in vlopses or (self.mastodon, self.myspace)]
        return FormService().build_questionnaire(Vlopse.objects.filter(pk__in=pks))

    @classmethod
    def _default_answers(cls):
        # FIXME: share between classes
        shared = ANSWERS
        shared.update({"test8": "REST API", "Z5": "Music archive"})
        return shared

    def _vlopse_answers(self, project: ResearchProject, vlopse: Vlopse) -> dict:
        return {
            answer.question.key: "FIXMEFILE"  # FIXME
            if answer.should_have_file_answer()
            else answer.value
            for answer in project.access_cases.get(vlopse=vlopse)
            .applications.get()
            .answers.all()
        }

    def state_user_and_files(self, **kwargs) -> dict:
        return {
            "state": WizardState(
                wizard_id="draft-1",
                vlopses=[self.mastodon.pk, self.myspace.pk],
                answers=kwargs.get("answers", self._default_answers()),
            ),
            "files": kwargs.get("files", {"cv": upload()}),
            "owner": self.user,
        }

    def test_specific_answer_is_set_on_case(self):
        project = create_research_project(**self.state_user_and_files())
        # TODO: add util func for th betlow
        mastodon_answers = self._vlopse_answers(project, self.mastodon)

        assert mastodon_answers == {
            "test1": "Pirmin Passugg",
            "test2": "a@x.org",
            "test3": "CHE",
            "test4": "1999-01-01",
            "test5": "2022-01-01",
            "test6": "FIXMEFILE",
            "test7": "",
            "test8": "REST API",
        }
        myspace_answers = self._vlopse_answers(project, self.myspace)
        assert myspace_answers == {
            "Z1": "Pirmin Passugg",
            "Z2": "a@x.org",
            "Z3": "",
            "Z4": "FIXMEFILE",
            "Z5": "Music archive",
        }

    def test_dsa_answer_is_not_stored_as_its_virtual(self):
        project = create_research_project(**self.state_user_and_files())
        assert project.dsa_answers.filter(question__key="test-access-mode").count() == 0
