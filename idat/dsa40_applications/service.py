from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)
from idat.dsa40_applications.states import changes_state, next_state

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
    no application). Its type moves that application to the next state
    (states.next_state), from whatever state it is in: an unexpected message is logged
    all the same. The event records the state.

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
