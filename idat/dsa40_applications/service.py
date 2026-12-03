from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)
from idat.dsa40_applications.states import Sent, State, changes_state, next_state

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


SHARING_FIELDS = ("allow_in_stats", "allow_citation", "allow_research")


def apply_sharing_settings_to_project(case: AccessCase) -> int:
    """Copies the given case's sharing settings to all other project cases.

    Returns:
        The number of other cases updated.
    """
    values = {field: getattr(case, field) for field in SHARING_FIELDS}
    other_cases = case.project.access_cases.exclude(pk=case.pk)
    with transaction.atomic():
        for c in other_cases:
            for field, value in values.items():
                setattr(c, field, value)
            # Each case is saved on its own, so auditlog records the change.
            c.save(update_fields=SHARING_FIELDS)
    return len(other_cases)
