from __future__ import annotations

import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    Answer,
    Communication,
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
    PDF_BYTES,
    AccessCaseFactory,
    file_metadata,
)
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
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

PLATFORM_CONFIGS = {
    "mastodon": {"mastodon-email": "email", "mastodon-title": "title"},
    "tiktok": {"tiktok-email": "email", "tiktok-title": "title", "tiktok-cv": "cv"},
}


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
    fixtures = ["mastodon"]

    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        cls.user = UserFactory.create()
        cls.mastodon = VlopseFactory.create(name="Mastodon")
        cls.tiktok = VlopseFactory.create(name="TikTok")
        cls.mastodon_config = VLOPSEMappingConfiguration.objects.create(
            vlopse=cls.mastodon
        )
        for key, value in PLATFORM_CONFIGS["mastodon"].items():
            MappingRule.objects.create(
                configuration=cls.mastodon_config, target=key, args=[value]
            )
        config = VLOPSEMappingConfiguration.objects.create(vlopse=cls.tiktok)
        for key, value in PLATFORM_CONFIGS["tiktok"].items():
            MappingRule.objects.create(configuration=config, target=key, args=[value])
        DsaQuestionFactory.create(
            key="cv",
            input_type=InputType.FILE_UPLOAD,
            config={"type": "file_upload", "types": [".pdf"]},
        )
        for key, text in [
            ("email", "Institutional e-mail"),
            ("title", "Project title"),
        ]:
            DsaQuestionFactory.create(key=key, text=text, input_type=InputType.TEXT)
        VlopseQuestionFactory.create(
            key="tiktok-cv",
            vlopse=cls.tiktok,
            input_type=InputType.FILE_UPLOAD,
            required=False,
            config={"type": "file_upload", "types": [".pdf"]},
        )
        for key, vlopse, required in [
            ("mastodon-email", cls.mastodon, True),
            ("mastodon-title", cls.mastodon, False),
            ("tiktok-email", cls.tiktok, True),
            ("tiktok-title", cls.tiktok, True),
        ]:
            VlopseQuestionFactory.create(
                key=key, vlopse=vlopse, required=required, input_type=InputType.TEXT
            )

    def state_user_and_files(self, **kwargs) -> dict:
        return {
            "state": WizardState(
                wizard_id="draft-1",
                vlopses=[self.mastodon.pk, self.tiktok.pk],
                answers=kwargs.get(
                    "answers",
                    {
                        "email": "a@x.org",
                        "title": "",
                        "cv": file_metadata(),
                        "tiktok-email": "tiktok@x.org",
                    },
                ),
            ),
            "files": kwargs.get(
                "files",
                {"cv": upload()},
            ),
            "owner": self.user,
        }


    def test_project_creates_an_application_draft_for_each_vlopse(self):
        project = create_research_project(**self.state_user_and_files())
        assert project.owner == self.user
        assert [
            (p.vlopse.name, p.case_state)
            for p in project.access_cases.order_by("vlopse__name")
        ] == [("Mastodon", CaseState.DRAFT), ("TikTok", CaseState.DRAFT)]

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
        tiktok_answers = {
            answer.question.key: answer.value
            for answer in project.access_cases.get(vlopse=self.tiktok)
            .applications.get()
            .answers.all()
        }
        assert tiktok_answers == {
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
        tiktok_application = project.access_cases.get(
            vlopse__name="TikTok"
        ).applications.get()
        assert project.files.count() == 1
        cv_upload = project.answers.get(question__key="cv").value
        tiktok_cv = tiktok_application.answers.get(question__key="tiktok-cv").value
        assert cv_upload == tiktok_cv


PDF_TYPES = (".pdf",)


def upload(name: str = "upload", data: bytes = PDF_BYTES) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type="application/octet-stream")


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
