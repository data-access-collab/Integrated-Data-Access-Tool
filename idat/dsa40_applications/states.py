"""The lifecycle of an access case, as a state machine:

- States (the nodes): ApplicationState, and CaseState, which follows from its
  application's state (case_state).
- Messages (the edges): the types of message exchanged with the platform, and the
  application state each one leads to (MESSAGE_TRANSITIONS, next_state).
- Case actions: what the researcher records about the case itself (data received, a
  complaint to the regulator), and the independent case state each one sets
  (CASE_ACTION_TRANSITIONS).

A state is a condition that changes over time; a message type is a fixed fact about one
event, and many types change no state at all.

The machine is lenient: the timeline records what really happened, and platforms don't
always follow the rules. Each transition lists the states it is expected from
(is_expected), but an event is never refused: it leads to its state from any state.

No model imports: models.py imports from here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from django.db import models
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from collections.abc import Set as AbstractSet

# --- States --------------------------------------------------------------------------


class ApplicationState(models.TextChoices):
    """The state of one application version, also recorded on each CaseEvent (the
    state the event left its application in)."""

    DRAFT = "DRAFT", _("Draft")
    PENDING = "PENDING", _("Pending")
    REQUIRES_RESPONSE = "REQUIRES_RESPONSE", _("Requires response")
    APPEALED = "APPEALED", _("Appealed")
    ACCEPTED = "ACCEPTED", _("Accepted")
    REJECTED = "REJECTED", _("Rejected")
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED", _("Modification requested")
    MODIFICATION_ACCEPTED = "MODIFICATION_ACCEPTED", _("Modification accepted")
    MODIFICATION_REJECTED = "MODIFICATION_REJECTED", _("Modification rejected")
    WITHDRAWN = "WITHDRAWN", _("Withdrawn")


class CaseState(models.TextChoices):
    """The state of an access case: derived from its current application's state
    (case_state), unless one of the INDEPENDENT_CASE_STATES is set on the case."""

    DRAFT = "DRAFT", _("Draft")
    OPEN = "OPEN", _("Open")
    DECIDED = "DECIDED", _("Decided")
    APPEAL_PENDING = "APPEAL_PENDING", _("Appeal pending")
    ABANDONED = "ABANDONED", _("Abandoned")

    # Independent: set on the case, not derived
    SUBMITTED_TO_REGULATOR = "SUBMITTED_TO_REGULATOR", _("Submitted to regulator")
    DATA_RECEIVED = "DATA_RECEIVED", _("Data received")


# Stored on the case (AccessCase.state); when set, they win over the derived state
INDEPENDENT_CASE_STATES = (
    CaseState.SUBMITTED_TO_REGULATOR,
    CaseState.DATA_RECEIVED,
)

# The case state each application state leads to
CASE_STATE_OF: dict[ApplicationState, CaseState] = {
    ApplicationState.DRAFT: CaseState.DRAFT,
    ApplicationState.PENDING: CaseState.OPEN,
    ApplicationState.REQUIRES_RESPONSE: CaseState.OPEN,
    ApplicationState.APPEALED: CaseState.APPEAL_PENDING,
    ApplicationState.ACCEPTED: CaseState.DECIDED,
    # Access stands while a modification is requested
    ApplicationState.MODIFICATION_REQUESTED: CaseState.DECIDED,
    ApplicationState.MODIFICATION_ACCEPTED: CaseState.DECIDED,
    ApplicationState.MODIFICATION_REJECTED: CaseState.DECIDED,
    ApplicationState.REJECTED: CaseState.DECIDED,
    ApplicationState.WITHDRAWN: CaseState.ABANDONED,
}


def case_state(application_state: str | None, independent_state: str = "") -> CaseState:
    """The state of an access case.

    Args:
        application_state: The state of the case's current application; None while
            the case has no application.
        independent_state: The independent state set on the case
            (AccessCase.state), if any.

    Returns:
        The independent state if set, else the one the application state leads to
        (DRAFT without an application).
    """
    if independent_state:
        return CaseState(independent_state)
    if application_state is None:
        return CaseState.DRAFT
    return CASE_STATE_OF[ApplicationState(application_state)]


# --- Messages: the events that move an application between states ---------------------


class MessageDirection(models.TextChoices):
    RECEIVED = "RECEIVED", _("Received from the platform")
    SENT = "SENT", _("Sent to the platform")


class ReceivedMessageType(models.TextChoices):
    INQUIRY_RESPONSE = "RECEIVED_INQUIRY_RESPONSE", _("Platform provided information")
    SUBMISSION_CONFIRMATION = (
        "RECEIVED_SUBMISSION_CONFIRMATION",
        _("Platform confirmed submission"),
    )
    INFO_REQUEST = "RECEIVED_INFO_REQUEST", _("Platform requested more information")
    REJECTION = "RECEIVED_REJECTION", _("Rejected")
    GRANT = "RECEIVED_GRANT", _("Access granted")
    MODIFICATION_GRANT = "RECEIVED_MODIFICATION_GRANT", _("Modification granted")
    MODIFICATION_REJECTION = (
        "RECEIVED_MODIFICATION_REJECTION",
        _("Modification rejected"),
    )
    OTHER = "RECEIVED_OTHER", _("Other message")


class SentMessageType(models.TextChoices):
    SUBMISSION = "SENT_SUBMISSION", _("You submitted your application")
    INFO_RESPONSE = "SENT_INFO_RESPONSE", _("You provided requested information")
    INQUIRY = "SENT_INQUIRY", _("You sent an inquiry")
    APPEAL = "SENT_APPEAL", _("You appealed the decision")
    MODIFICATION_REQUEST = "SENT_MODIFICATION_REQUEST", _("You requested modifications")
    WITHDRAWAL = "SENT_WITHDRAWAL", _("Withdrawal")
    OTHER = "SENT_OTHER", _("Other message")


class Transition(NamedTuple):
    """Where an event is expected and where it leads."""

    # The states it is expected from (is_expected)
    expected_from: AbstractSet[ApplicationState]
    # The state it leads to; None: the application keeps its state
    leads_to: ApplicationState | None


State = ApplicationState
Sent = SentMessageType
Received = ReceivedMessageType

# Submitted and not withdrawn: everything a withdrawal or a plain message can follow
SUBMITTED = set(State) - {State.DRAFT, State.WITHDRAWN}
# Waiting for the platform's decision
UNDER_REVIEW = {State.PENDING, State.REQUIRES_RESPONSE, State.APPEALED}
# Access granted and standing
ACCESS_STANDS = {
    State.ACCEPTED,
    State.MODIFICATION_ACCEPTED,
    State.MODIFICATION_REJECTED,
}

# What each message type does to the case's current application
MESSAGE_TRANSITIONS: dict[str, Transition] = {
    # Submission
    Sent.SUBMISSION: Transition(
        expected_from={State.DRAFT},
        leads_to=State.PENDING,
    ),
    Received.SUBMISSION_CONFIRMATION: Transition(
        expected_from={State.PENDING},
        leads_to=State.PENDING,
    ),
    # Review
    Received.INFO_REQUEST: Transition(
        expected_from={State.PENDING},
        leads_to=State.REQUIRES_RESPONSE,
    ),
    Sent.INFO_RESPONSE: Transition(
        expected_from={State.REQUIRES_RESPONSE},
        leads_to=State.PENDING,
    ),
    # Decision, also on appeal
    Received.GRANT: Transition(
        expected_from=UNDER_REVIEW,
        leads_to=State.ACCEPTED,
    ),
    Received.REJECTION: Transition(
        expected_from=UNDER_REVIEW,
        leads_to=State.REJECTED,
    ),
    Sent.APPEAL: Transition(
        expected_from={State.REJECTED},
        leads_to=State.APPEALED,
    ),
    # Modifications
    Sent.MODIFICATION_REQUEST: Transition(
        expected_from=ACCESS_STANDS,
        leads_to=State.MODIFICATION_REQUESTED,
    ),
    Received.MODIFICATION_GRANT: Transition(
        expected_from={State.MODIFICATION_REQUESTED},
        leads_to=State.MODIFICATION_ACCEPTED,
    ),
    Received.MODIFICATION_REJECTION: Transition(
        expected_from={State.MODIFICATION_REQUESTED},
        leads_to=State.MODIFICATION_REJECTED,
    ),
    # Withdrawal
    Sent.WITHDRAWAL: Transition(
        expected_from=SUBMITTED,
        leads_to=State.WITHDRAWN,
    ),
    # Keep the state
    Received.INQUIRY_RESPONSE: Transition(expected_from=SUBMITTED, leads_to=None),
    Received.OTHER: Transition(expected_from=SUBMITTED, leads_to=None),
    Sent.INQUIRY: Transition(expected_from=SUBMITTED, leads_to=None),
    Sent.OTHER: Transition(expected_from=SUBMITTED, leads_to=None),
}


def changes_state(message_type: str) -> bool:
    """Whether a message of this type leads to a state (and so needs an
    application)."""
    return MESSAGE_TRANSITIONS[message_type].leads_to is not None


def next_state(current: str, message_type: str) -> ApplicationState:
    """The application's state after a message of this type, from any state
    (lenient: see is_expected)."""
    return MESSAGE_TRANSITIONS[message_type].leads_to or ApplicationState(current)


def is_expected(current: str, message_type: str) -> bool:
    """Whether a message of this type is expected in the application's state."""
    return current in MESSAGE_TRANSITIONS[message_type].expected_from


def expected_messages(current: str) -> set[str]:
    """The message types expected in the application's state."""
    return {
        message_type
        for message_type, transition in MESSAGE_TRANSITIONS.items()
        if current in transition.expected_from
    }


# --- Case actions: the events that set an independent case state -------------------


class CaseAction(models.TextChoices):
    """What the researcher records about the case itself, outside the messages with
    the platform. Not logged yet: CaseEvent has no field for it."""

    DATA_RECEIVED = "DATA_RECEIVED", _("Data received")
    COMPLAINT_SUBMITTED = "COMPLAINT_SUBMITTED", _("Complaint submitted to regulator")


class CaseTransition(NamedTuple):
    """Where a case action is expected and the independent state it sets."""

    # The case states it is expected from
    expected_from: AbstractSet[CaseState]
    # The independent state it sets
    leads_to: CaseState


CASE_ACTION_TRANSITIONS: dict[CaseAction, CaseTransition] = {
    CaseAction.DATA_RECEIVED: CaseTransition(
        expected_from={CaseState.DECIDED},
        leads_to=CaseState.DATA_RECEIVED,
    ),
    CaseAction.COMPLAINT_SUBMITTED: CaseTransition(
        expected_from={
            CaseState.DECIDED,
            CaseState.APPEAL_PENDING,
            CaseState.DATA_RECEIVED,
        },
        leads_to=CaseState.SUBMITTED_TO_REGULATOR,
    ),
}
