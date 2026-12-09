from __future__ import annotations

import hashlib
import logging
import pathlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import filetype
from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.utils.translation import gettext as _

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
    DSAAnswer,
    ResearchProject,
    VersionedUploadedFile,
    VLOPSEAnswer,
)
from idat.dsa40_applications.states import Sent, State, changes_state, next_state
from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_wizard.forms import (
    CLIENT_FILE_TYPES,
    is_unanswered,
)
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    import datetime

    from django.core.files.uploadedfile import UploadedFile as DjangoUploadedFile

    from idat.dsa40_wizard.state import WizardState

DEFAULT_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

form_service = FormService()


def default_application(
    case: AccessCase, message_type: str | None
) -> AccessApplication | None:
    """The version a message is logged for unless the researcher picks another: a
    Submission sends the newest version while it is a draft; anything else concerns
    the active one (AccessCase.active_application). The log dialog follows the same
    rule (logMessageDialog)."""
    latest = case.latest_application
    if message_type == Sent.SUBMISSION and latest and latest.state == State.DRAFT:
        return latest
    return case.active_application


def log_communication(  # noqa: PLR0913 — keyword-only fields of the message
    case: AccessCase,
    *,
    application: AccessApplication | None = None,
    event_date: datetime.date,
    message_direction: Communication.MessageDirection | str,
    message_type: str,
    message: str = "",
    message_withheld: bool = False,
    note: str = "",
) -> CaseEvent:
    """Logs a message exchanged with the platform on the case: a CaseEvent with its
    Communication.

    Every message belongs to one application version: the given one, else
    default_application (none while the case has no application). Its type moves that
    version to the next state (states.next_state), from whatever state it is in.
    The event records the state.

    Args:
        case: The access case the message belongs to.
        application: The version it concerns; a version of ``case``.
        event_date: The day the message was received or sent. Events of the same
            day keep the order they were logged in (created_at).
        message_direction: Whether it was received from or sent to the platform.
        message_type: A Communication.ReceivedType or SentType value of that
            direction.
        message: The message's text.
        message_withheld: The researcher chose not to record the message.
        note: The researcher's own note on it.

    Returns:
        The new CaseEvent; its Communication is ``event.communication``.

    Raises:
        ValueError: The type changes the state, but the case has no application; or
            the version belongs to another case.
    """
    if application is None:
        application = default_application(case, message_type)
    elif application.access_case_id != case.pk:
        msg = "The application belongs to another case."
        raise ValueError(msg)

    if application is None:
        if changes_state(message_type):
            msg = "A message that changes the state needs an application."
            raise ValueError(msg)
        state = AccessApplication.State.DRAFT
    else:
        state = next_state(application.state, message_type)

    with transaction.atomic():
        # TODO: A message upload is not yet handled.
        event = CaseEvent.objects.create(
            access_case=case,
            access_application=application,
            state=state,
            event_date=event_date,
            note=note,
        )
        Communication.objects.create(
            event=event,
            message_direction=message_direction,
            message_type=message_type,
            message=message,
            message_withheld=message_withheld,
        )
        if application is not None and application.state != state:
            application.state = state
            application.save(update_fields=["state"])
    return event


# @transaction.atomic
# def update_answers(
#     application: AccessApplication,
#     answers: dict[str, object],  # Will this from wizard state as well?
# ) -> AccessApplication:
#     """
#     Apply answers {question_key: value}.
#     Returns the application that was actually edited. For a submitted
#     application this is a NEW draft copy, so callers must use the return value.
#     """
#     if not application.is_editable_in_place:
#         application = application.copy_as_draft()
#     elif application.state == ApplicationState.READY:
#         _validate(application)
#
#     # TODO: Use form_handler here and map questions
#
#     questions = {
#         q.key: q for q in PlatformSpecificAnswer.objects.filter(key__in=answers)
#     }
#     for key, value in answers.items():
#         VLOPSEAnswer.objects.update_or_create(
#             application=application, question=questions[key], defaults={"value": value}
#         )
#     return application


# @transaction.atomic
# def mark_ready(application: AccessApplication) -> AccessApplication:
#     _require_state(application, State.DRAFT)
#     _validate(application)
#     # TODO: create a CaseStatusEvent here
#     case = application.access_case
#     case.save(update_fields=["state"])
#     return application


# @transaction.atomic
# def submit(application: AccessApplication) -> AccessApplication:
#     _require_state(application, ApplicationState.READY)
#     _validate(application)
#     # TODO: create a CaseStatusEvent here
#     case = application.access_case
#     case.state = ApplicationState.READY
#     case.save(update_fields=["state"])
#
#     application.submitted_at = timezone.now()
#     application.save(update_fields=["submitted_at"])
#     return application


# content types the browser reports but the content can't confirm
UNSNIFFABLE_TYPES = {"text/plain"}
#
#
# class FileValidationError(Exception):
#     """An uploaded file was rejected; the message is user-facing."""
#
#
# class ApplicationFilesError(Exception):
#     """Files of a draft were missing or rejected: {question key: message}."""
#
#     def __init__(self, errors: dict[str, str]) -> None:
#         super().__init__(errors)
#         self.errors = errors
#
#
# @dataclass(frozen=True)
# class FileContent:
#     """A validated file, ready to be stored as an UploadedFile."""
#
#     name: str
#     content_type: str
#     size: int
#     sha256: str
#     data: bytes
#
#     @property
#     def metadata(self) -> dict[str, Any]:
#         return {
#             "name": self.name,
#             "size": self.size,
#             "type": self.content_type,
#             "sha256": self.sha256,
#         }
#
#
# def validate_uploaded_file(
#     upload: DjangoUploadedFile,
#     *,
#     allowed_types: tuple[str, ...],
#     max_size: int,
#     expected: dict[str, Any] | None = None,
# ) -> FileContent:
#     """Check an uploaded file: allowed extension, not empty, at most `max_size`,
#     and content matching the extension. With `expected` (the metadata the browser
#     stored in the wizard), the file is named after it and must be exactly the one
#     described.
#
#     Raises FileValidationError with a user-facing message.
#     """
#     name = expected["name"] if expected else upload.name
#     name = pathlib.Path(name or "").name
#     extension = pathlib.Path(name).suffix.lower()
#     if extension not in allowed_types:
#         raise FileValidationError(
#             _("Only these file types are allowed: %(types)s.")
#             % {"types": ", ".join(allowed_types)}
#         )
#     if not upload.size:
#         raise FileValidationError(_("The file is empty."))
#     if upload.size > max_size:
#         raise FileValidationError(
#             _("The file must not be larger than %(size)s MB.")
#             % {"size": round(max_size / 1024 / 1024)}
#         )
#
#     data = upload.read()
#     content_type = CLIENT_FILE_TYPES[extension]
#     guessed = filetype.guess_mime(data)
#     if content_type in UNSNIFFABLE_TYPES:
#         # plain text has no signature; reject binaries of a known type
#         content_matches = guessed is None
#     else:
#         content_matches = guessed == content_type
#     if not content_matches:
#         raise FileValidationError(
#             _("The file's content doesn't match its type (%(extension)s).")
#             % {"extension": extension}
#         )
#
#     content = FileContent(
#         name=name,
#         content_type=content_type,
#         size=len(data),
#         sha256=hashlib.sha256(data).hexdigest(),
#         data=data,
#     )
#     if expected is not None and content.metadata != expected:
#         raise FileValidationError(
#             _("The file differs from the one you selected. Please select it again.")
#         )
#     return content
#
#
# def store_file_version(answer: BaseAnswer, content: FileContent) -> UploadedFile:
#     """Add `content` as the answer's next file version and make it the answer's
#     value."""
#     latest = answer.files.aggregate(latest=Max("version"))["latest"] or 0
#     uploaded = UploadedFile.objects.create(
#         answer=answer,
#         version=latest + 1,
#         name=content.name,
#         content_type=content.content_type,
#         size=content.size,
#         sha256=content.sha256,
#         data=content.data,
#     )
#     answer.value = content.metadata
#     answer.save(update_fields=["value"])
#     return uploaded
#
#
# def validate_draft_files(
#     state: WizardState,
#     questions: dict[str, DSAQuestion],
#     files: dict[str, DjangoUploadedFile],
# ) -> dict[str, FileContent]:
#     """The uploaded files of every answered file question, validated against the
#     metadata in the draft. Raises ApplicationFilesError naming each missing or
#     rejected file."""
#     max_size = FileUploadSettings.load().max_file_size
#     contents: dict[str, FileContent] = {}
#     errors: dict[str, str] = {}
#     for key, value in state["answers"].items():
#         question = questions.get(key)
#         if question is None or question.input_type != InputType.FILE_UPLOAD:
#             continue
#         if is_unanswered(value):
#             continue
#         upload = files.get(key)
#         if upload is None or not isinstance(value, dict):
#             errors[key] = _(
#                 "The file isn't stored in this browser anymore. Please select it again."
#             )
#             continue
#         try:
#             contents[key] = validate_uploaded_file(
#                 upload,
#                 allowed_types=get_question_file_types(question),
#                 max_size=max_size,
#                 expected=value,
#             )
#         except FileValidationError as err:
#             errors[key] = str(err)
#     if errors:
#         raise ApplicationFilesError(errors)
#     return contents
#


class FileValidationError(Exception):
    """An uploaded file was rejected; the message is user-facing."""


class ApplicationFilesError(Exception):
    """Files of a draft were missing or rejected: {question key: message}."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass(frozen=True)
class FileContent:
    """A validated file, ready to be stored as an UploadedFile."""

    name: str
    content_type: str
    size: int
    sha256: str
    data: bytes

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "size": self.size,
            "type": self.content_type,
            "sha256": self.sha256,
        }


def validate_uploaded_file(
    upload: DjangoUploadedFile,
    *,
    allowed_types: tuple[str, ...],
    max_size: int,
    expected: dict[str, Any] | None = None,
) -> FileContent:
    """Check an uploaded file: allowed extension, not empty, at most `max_size`,
    and content matching the extension. With `expected` (the metadata the browser
    stored in the wizard), the file is named after it and must be exactly the one
    described.

    Raises FileValidationError with a user-facing message.
    """
    logger.info("Validating %s..", upload)
    name = expected["name"] if expected else upload.name
    name = pathlib.Path(name or "").name
    extension = pathlib.Path(name).suffix.lower()
    if len(allowed_types) and extension not in allowed_types:
        raise FileValidationError(
            _("Only these file types are allowed: %(types)s.")
            % {"types": ", ".join(allowed_types)}
        )
    if not upload.size:
        raise FileValidationError(_("The file is empty."))
    if upload.size > max_size:
        raise FileValidationError(
            _("The file must not be larger than %(size)s MB.")
            % {"size": round(max_size / 1024 / 1024)}
        )

    data = upload.read()
    content_type = CLIENT_FILE_TYPES[extension]
    guessed = filetype.guess_mime(data)
    # TODO: this is handled in the wizard already? At least I should assume.
    if content_type in UNSNIFFABLE_TYPES:
        # plain text has no signature; reject binaries of a known type
        content_matches = guessed is None
    else:
        content_matches = guessed == content_type
    if not content_matches:
        raise FileValidationError(
            _("The file's content doesn't match its type (%(extension)s).")
            % {"extension": extension}
        )

    content = FileContent(
        name=name,
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
    )
    logger.info("Created file content %s.", content)
    if expected is not None and content.metadata != expected:
        raise FileValidationError(
            _("The file differs from the one you selected. Please select it again.")
        )
    return content


def store_file_version(
    content: FileContent, uploader: AbstractBaseUser, project: ResearchProject
) -> VersionedUploadedFile:
    """Add `content` as the answer's next file version and make it the answer's
    value."""

    uploaded = VersionedUploadedFile.objects.create(
        creator=uploader,
        name=content.name,
        data=content.data,
        project=project,
    )
    return uploaded


logger = logging.getLogger(__name__)


def _tmp_get_file_size():
    return DEFAULT_MAX_FILE_SIZE


def read_question_file_type(unk: DSAQuestion) -> tuple[str, ...]:

    # config={"type": "file_upload", "types": [".pdf"]},
    assert unk.input_type == InputType.FILE_UPLOAD
    # TODO: Creating a Question in the Admin View without a config should error, right?
    # TODO: AHh no, its even the DSA Question thats invalid..
    vals = unk.config and unk.config.get("types")
    if vals is None:
        logger.warning("No file type validation configured for %s", unk.key)
        return ()
    return vals


def validate_draft_files(
    state: dict[str, MappingInput],
    questions: dict[str, DSAQuestion],
    files: dict[str, DjangoUploadedFile],
) -> dict[str, FileContent]:
    """The uploaded files of every answered file question, validated against the
    metadata in the draft. Raises ApplicationFilesError naming each missing or
    rejected file."""
    max_size = _tmp_get_file_size()
    contents: dict[str, FileContent] = {}
    errors: dict[str, str] = {}
    for key, answer in state.items():
        value = answer.value
        question = questions.get(key)
        logger.info(
            "Checking file %s (%s): %s", key, question and question.input_type, answer
        )
        if question is None or question.input_type != InputType.FILE_UPLOAD:
            continue
        if is_unanswered(value):
            continue
        upload = files.get(key)
        if upload is None:
            errors[key] = _(
                "The file isn't stored in this browser anymore. Please select it again."
            )
            continue
        if not isinstance(value, dict):
            print(type(value))
            errors[key] = _(f"The value isnt a dict {value}")
            continue

        try:
            contents[key] = validate_uploaded_file(
                upload,
                allowed_types=read_question_file_type(question),
                max_size=max_size,
                expected=value,
            )
        except FileValidationError as err:
            errors[key] = str(err)
    if errors:
        raise ApplicationFilesError(errors)
    return contents


@transaction.atomic
def create_empty_research_project(
    owner: AbstractBaseUser, state: WizardState, files: dict[str, DjangoUploadedFile]
):
    pass


@transaction.atomic
def create_research_project(
    owner: AbstractBaseUser,
    state: WizardState,
    files: dict[str, DjangoUploadedFile],
) -> ResearchProject:
    # TODO: this actually feels like creating a project?
    """Persist a draft: one PlatformApplication per selected VLOPSE, an Answer per
    answered question, the platforms' overrides, and the files (version 1).

    Expects a draft the review step accepts (every mapped question stored, answers
    valid). Raises ApplicationFilesError before writing anything if a file is
    missing or rejected.
    """

    logger.info(f"Creating research project from {state=}..")
    answers = {
        key: MappingInput(question_id=key, value=value)
        for key, value in state["answers"].items()
    }

    vlopses = Vlopse.objects.filter(pk__in=state["vlopses"])
    # TODO: Hand the questionaire from outside probably
    questionaire = form_service.build_questionaire(vlopses)
    keys = set(state["answers"])
    dsa_questions = DSAQuestion.objects.in_bulk(keys, field_name="key")
    logger.info("%s relevant dsa questions..", len(dsa_questions))
    contents = validate_draft_files(answers, dsa_questions, files)

    # First we create the project + dsa answers
    project = ResearchProject.objects.create(owner=owner)
    logger.info("Created %s project", project.title)
    uploads = {}
    for key, value in state["answers"].items():
        if key not in dsa_questions or is_unanswered(value):
            continue
        question = dsa_questions[key]
        dsa_answer = {"project": project, "question": question}
        if key in contents:
            logger.info("Uploading file %s..", key)

            uploads[key] = store_file_version(contents[key], owner, project)
            dsa_answer["file"] = uploads[key]
        else:
            dsa_answer["_value"] = value

        DSAAnswer.objects.create(**dsa_answer)

    # Then, we transform the question to the targets and start storing them
    results = form_service.transform(questionaire, answers)

    for vlopse, result in results.items():
        case = AccessCase.objects.create(project=project, vlopse=vlopse)

        application = AccessApplication.objects.create(access_case=case)
        result_answers = result.form
        vlopse_questions = VLOPSEQuestion.objects.in_bulk(
            result_answers.keys(), field_name="key"
        )
        for key, data in result_answers.items():
            question = vlopse_questions[key]
            value = data.value
            dsa_answer = {
                "application": application,
                "question": question,
            }

            if question.input_type == InputType.FILE_UPLOAD:
                ancestors = result.ancestors(question)
                if len(ancestors) > 1:
                    raise NotImplementedError
                dsa_answer["file"] = uploads[ancestors[0].key]
            else:
                dsa_answer["_value"] = value
            logger.info("Creating vlopse from %s", dsa_answer)

            VLOPSEAnswer.objects.create(**dsa_answer)

    return project
