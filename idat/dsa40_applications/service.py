from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction
from django.forms import ValidationError
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
    ResearchProject,
    VLOPSEAnswer,
)
from idat.dsa40_applications.states import Sent, State, changes_state, next_state
from idat.dsa40_form_handler.models import DSAQuestion
from idat.dsa40_wizard.forms import is_unanswered
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_wizard.state import WizardState
    from idat.users.models import User


if TYPE_CHECKING:
    import datetime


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


@transaction.atomic
def create_research_project(
    owner: User,
    state: WizardState,
) -> ResearchProject:
    """Persist a draft: one Application per selected VLOPSE, an Answer per
    answered question + the platforms' overrides.
    Creates an intermediate AccessCase object as a link.
    """
    # TODO: validate file uploads
    # TODO: use questionaire to separate platform specific from non platform specific
    keys = set(state["answers"])
    questions = DSAQuestion.objects.in_bulk(keys, field_name="key")

    project = ResearchProject.objects.create(owner=owner)
    vlopses = Vlopse.objects.in_bulk(state["vlopses"])
    cases = {
        vlopse_id: AccessCase.objects.create(project=project, vlopse=vlopses[vlopse_id])
        for vlopse_id in state["vlopses"]
        if vlopse_id in vlopses
    }
    for case in cases.values():
        application_draft = AccessApplication.objects.create(
            access_case=case, state=State.DRAFT
        )
        for key, value in state["answers"].items():
            if key not in questions or is_unanswered(value):
                continue
            answer = VLOPSEAnswer.objects.create(  # noqa: F841
                application=application_draft, key=key, value=value
            )

    return project
