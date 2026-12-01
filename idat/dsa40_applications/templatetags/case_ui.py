"""Display mappings for access cases: {% load case_ui %}.

{% with icon=event.state|state_icon %}
  <c-timeline-event :icon="icon.icon" :icon-label="icon.label" :tone="icon.color" … />
{% endwith %}
<c-badge :tone="application.state|application_tone" … />
"""

from __future__ import annotations

from typing import Literal, NamedTuple

from django import template
from django.utils.translation import gettext as _

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)
from idat.dsa40_applications.states import CaseState

register = template.Library()

# The tones <c-timeline-event>, <c-lifecycle-step> and <c-badge> map to a colour
Tone = Literal["info", "success", "warning", "danger", "neutral"]


class StateIcon(NamedTuple):
    icon: str
    color: Tone
    # What the icon stands for, for screen readers; the filters fill it in
    label: str = ""


State = AccessApplication.State
Received = Communication.ReceivedType
Sent = Communication.SentType

# The icon of each state a CaseEvent leaves (timeline, header badge); states only the
# platform's own process reaches (appealed) get the fallback
_STATE_ICON: dict[State, StateIcon] = {
    State.DRAFT: StateIcon("pencil", "neutral"),
    State.PENDING: StateIcon("clock", "info"),
    State.REQUIRES_RESPONSE: StateIcon("alert-triangle", "warning"),
    State.REJECTED: StateIcon("x", "danger"),
    State.MODIFICATION_REJECTED: StateIcon("x", "danger"),
    State.ACCEPTED: StateIcon("check", "success"),
    State.MODIFICATION_ACCEPTED: StateIcon("check", "success"),
    State.MODIFICATION_REQUESTED: StateIcon("wrench", "info"),
    State.WITHDRAWN: StateIcon("circle", "neutral"),
}
_FALLBACK_ICON = StateIcon("info", "neutral")
# Messages: the icon of their type, independent of the state they leave (a submission
# and its confirmation are milestones, though the application is only pending)
_MESSAGE_ICON: dict[str, StateIcon] = {
    Received.INQUIRY_RESPONSE: StateIcon("inbox", "info"),
    Received.SUBMISSION_CONFIRMATION: StateIcon("check", "success"),
    Received.INFO_REQUEST: StateIcon("alert-triangle", "warning"),
    Received.REJECTION: StateIcon("x", "danger"),
    Received.GRANT: StateIcon("check", "success"),
    Received.MODIFICATION_GRANT: StateIcon("check", "success"),
    Received.MODIFICATION_REJECTION: StateIcon("x", "danger"),
    Received.OTHER: StateIcon("inbox", "info"),
    Sent.SUBMISSION: StateIcon("check", "success"),
    Sent.INFO_RESPONSE: StateIcon("check", "success"),
    Sent.INQUIRY: StateIcon("send", "info"),
    Sent.APPEAL: StateIcon("send", "warning"),
    Sent.MODIFICATION_REQUEST: StateIcon("wrench", "info"),
    Sent.WITHDRAWAL: StateIcon("circle", "neutral"),
    Sent.OTHER: StateIcon("send", "info"),
}

_APPLICATION_STATE_TONE: dict[State, Tone] = {
    State.DRAFT: "warning",
    State.REQUIRES_RESPONSE: "warning",
    State.ACCEPTED: "success",
    State.MODIFICATION_ACCEPTED: "success",
    State.REJECTED: "danger",
    State.MODIFICATION_REJECTED: "danger",
    State.WITHDRAWN: "neutral",
}
_FALLBACK_APPLICATION_TONE: Tone = "info"

# DECIDED has none: _DECIDED_TONE gives it by the application's state
_CASE_STATE_TONE: dict[CaseState, Tone] = {
    CaseState.DRAFT: "neutral",
    CaseState.OPEN: "info",
    CaseState.APPEAL_PENDING: "warning",
    CaseState.ABANDONED: "neutral",
    CaseState.SUBMITTED_TO_REGULATOR: "warning",
    CaseState.DATA_RECEIVED: "success",
}

# Tone of a DECIDED case, by the application state it was decided in: green while
# access stands (a rejected modification keeps the original grant), red if refused
_DECIDED_TONE: dict[State, Tone] = {
    State.ACCEPTED: "success",
    State.MODIFICATION_REQUESTED: "success",
    State.MODIFICATION_ACCEPTED: "success",
    State.MODIFICATION_REJECTED: "success",
    State.REJECTED: "danger",
}

# <c-platform-status-chip> status of an application state (the chip shows the
# platform's application, not the case)
_CHIP_STATUS: dict[State, str] = {
    State.DRAFT: "draft",
    State.PENDING: "in-review",
    State.REQUIRES_RESPONSE: "clarification-requested",
    State.APPEALED: "in-review",
    State.ACCEPTED: "granted",
    State.MODIFICATION_REQUESTED: "granted",
    State.MODIFICATION_ACCEPTED: "granted",
    State.MODIFICATION_REJECTED: "granted",
    State.REJECTED: "rejected",
    State.WITHDRAWN: "withdrawn",
}


@register.filter
def state_icon(state: str) -> StateIcon:
    """Icon, tone and label (the state's name) of the state a CaseEvent left
    (CaseEvent.state)."""
    label = State(state).label if state in State.values else ""
    return _STATE_ICON.get(state, _FALLBACK_ICON)._replace(label=label)


@register.filter
def event_icon(event: CaseEvent) -> StateIcon:
    """Icon, tone and label of a timeline event: a message gets the icon of its type
    and the name of its direction (e.g. "Sent to the platform"), any other event (a
    new version) those of its state."""
    if event.is_message:
        communication = event.communication
        marker = _MESSAGE_ICON.get(communication.message_type, _FALLBACK_ICON)
        return marker._replace(label=communication.get_message_direction_display())
    return state_icon(event.state)


@register.filter
def event_title(event: CaseEvent) -> str:
    """Title of a CaseEvent in the timeline and its dialog: the version a submission
    sent or a draft created, a message's type, else the state."""
    application = event.access_application
    if event.is_message:
        communication = event.communication
        if application and communication.message_type == Sent.SUBMISSION:
            return _("Submitted application v%(version)s to %(platform)s") % {
                "version": application.version,
                "platform": event.access_case.vlopse.name,
            }
        return communication.get_message_type_display()
    if application and event.state == State.DRAFT:
        return _("Application v%(version)s generated") % {
            "version": application.version
        }
    return event.get_state_display()


@register.filter
def application_tone(state: str) -> Tone:
    """<c-badge> tone of an AccessApplication state."""
    return _APPLICATION_STATE_TONE.get(state, _FALLBACK_APPLICATION_TONE)


@register.filter
def case_tone(case: AccessCase) -> Tone:
    """<c-badge> tone of a case's state (AccessCase.case_state). A decided case is
    green while access stands, red when it was refused (_DECIDED_TONE)."""
    state = case.case_state
    if state == CaseState.DECIDED:
        # Only derived, so the case has an application
        return _DECIDED_TONE[case.current_application.state]
    return _CASE_STATE_TONE[state]


@register.filter
def chip_status(case: AccessCase) -> str:
    """<c-platform-status-chip> status of a case: its current application's state
    ("draft" without an application)."""
    application = case.current_application
    return _CHIP_STATUS[State(application.state)] if application else "draft"
