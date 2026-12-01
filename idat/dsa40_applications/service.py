from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)

if TYPE_CHECKING:
    import datetime


def log_communication(  # noqa: PLR0913 — keyword-only fields of the message
    case: AccessCase,
    *,
    event_date: datetime.date,
    message_direction: Communication.MessageDirection | str,
    message_type: str,
    message: str = "",
    message_withheld: bool = False,
    note: str = "",
) -> CaseEvent:
    """Logs a message exchanged with the platform on the case: a CaseEvent with its
    Communication.

    Every message belongs to the case's current application (none while the case has
    no application). A type in Communication.STATE_AFTER puts that application in its
    state; other types keep the case's current state. The event records the state.

    Args:
        case: The access case the message belongs to.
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
        ValueError: The type changes the state, but the case has no application.
    """
    application = case.current_application
    new_state = Communication.STATE_AFTER.get(message_type)
    if new_state is not None and application is None:
        msg = "A message that changes the state needs an application."
        raise ValueError(msg)
    if new_state is None:
        current = case.current_state
        state = current.state if current else AccessApplication.State.DRAFT
    else:
        state = new_state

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
        if new_state is not None:
            application.state = new_state
            application.save(update_fields=["state"])
    return event
