from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
    DSAAnswer,
    ResearchProject,
    VLOPSEAnswer,
)
from idat.dsa40_applications.states import Sent, State, changes_state, next_state
from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_wizard.forms import is_unanswered
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    import datetime

    from idat.dsa40_wizard.state import WizardState
    from idat.users.models import User

logger = logging.getLogger(__name__)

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


def _get_project_title(state: WizardState) -> str:
    # TODO: Could increment (Untitled, Untilted (1), ...),
    # but lets keep code written in a rush to a minimum ;)
    research_title = state["answers"].get("research-title", "")
    if is_unanswered(research_title):
        title = timezone.localdate()
        return f"Untitled project - {title}"
    return research_title


@transaction.atomic
def create_research_project(
    owner: User,
    state: WizardState,
) -> ResearchProject:
    """Persist a draft: one AccessApplication per selected VLOPSE with answered
    question

    Expects a draft the review step accepts (every mapped question stored, answers
    valid).
    """
    # TODO: Both store work flows are so similar right now, adjust to smallen this func

    answers = {
        key: MappingInput(question_id=key, value=value)
        for key, value in state["answers"].items()
    }

    vlopses = Vlopse.objects.filter(pk__in=state["vlopses"])
    # TODO(refactor): build questionaire in wizard view, then send it with it
    questionaire = form_service.build_questionnaire(vlopses)
    keys = set(state["answers"])
    dsa_questions = DSAQuestion.objects.in_bulk(keys, field_name="key")
    logger.info("%s relevant dsa questions..", len(dsa_questions))

    # First we create the project + dsa answers
    project = ResearchProject.objects.create(
        owner=owner, title=_get_project_title(state)
    )
    logger.info("Created %s project", project.title)
    for key, value in state["answers"].items():
        if key not in dsa_questions or is_unanswered(value):
            continue
        question = dsa_questions[key]
        dsa_answer = {"project": project, "question": question}
        dsa_answer["_value"] = value

        DSAAnswer.objects.create(**dsa_answer)

    # Then, we transform the question to the targets and start storing them
    results = form_service.transform_answers(questionaire, answers)
    for vlopse, result in results.items():
        if len(result.errors) > 0:
            logger.error(
                "Can't create application for errorenous transformation: %s.",
                result.errors,
            )
        case = AccessCase.objects.create(project=project, vlopse=vlopse)

        application = AccessApplication.objects.create(access_case=case)
        result_answers = result.form_initials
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

            dsa_answer["_value"] = value
            logger.info(
                "Answer to %s question %s was %s.", application.vlopse.name, key, value
            )
            logger.info("Creating vlopse from %s", dsa_answer)
            if question.input_type == InputType.FILE_UPLOAD:
                logger.warning(
                    "SYKE, not yet implemented. skipping %s for now.", dsa_answer
                )
                continue

            VLOPSEAnswer.objects.create(**dsa_answer)

    return project
