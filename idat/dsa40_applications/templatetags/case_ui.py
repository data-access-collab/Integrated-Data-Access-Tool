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

from idat.dsa40_applications.models import AccessApplication, CaseEvent, Communication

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
    Received.OTHER: StateIcon("inbox", "info"),
    Sent.SUBMISSION: StateIcon("check", "success"),
    Sent.INFO_RESPONSE: StateIcon("check", "success"),
    Sent.INQUIRY: StateIcon("send", "info"),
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
