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

# The icon of each state a CaseEvent leaves (timeline, header badge); states only the
# platform's own process reaches (pending, appealed) get the fallback
_STATE_ICON: dict[State, StateIcon] = {
    State.DRAFT: StateIcon("pencil", "neutral"),
    State.SUBMITTED: StateIcon("check", "success"),
    State.REQUIRES_RESPONSE: StateIcon("alert-triangle", "warning"),
    State.REJECTED: StateIcon("x", "danger"),
    State.MODIFICATION_REJECTED: StateIcon("x", "danger"),
    State.ACCEPTED: StateIcon("check", "success"),
    State.MODIFICATION_ACCEPTED: StateIcon("check", "success"),
    State.WITHDRAWN: StateIcon("circle", "neutral"),
}
_FALLBACK_ICON = StateIcon("info", "neutral")
# Messages that keep the state: their direction
_MESSAGE_ICON: dict[Communication.MessageDirection, StateIcon] = {
    Communication.MessageDirection.RECEIVED: StateIcon("inbox", "info"),
    Communication.MessageDirection.SENT: StateIcon("send", "info"),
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
    """Icon, tone and label of a timeline event: a message that keeps the case state
    gets the icon and name of its direction (inbox / send), any other event those of
    its state."""
    communication = event.communication if event.is_message else None
    if communication and not communication.changes_state:
        marker = _MESSAGE_ICON.get(communication.message_direction, _FALLBACK_ICON)
        return marker._replace(label=communication.get_message_direction_display())
    return state_icon(event.state)


@register.filter
def event_title(event: CaseEvent) -> str:
    """Title of a CaseEvent in the timeline and its dialog: a message's type, the
    version a draft created or a submission sent, else the state."""
    application = event.access_application
    if event.is_message:
        return event.communication.get_message_type_display()
    if application and event.state == State.DRAFT:
        return _("Application v%(version)s generated") % {
            "version": application.version
        }
    if application and event.state == State.SUBMITTED:
        return _("Submitted application v%(version)s to %(platform)s") % {
            "version": application.version,
            "platform": event.access_case.vlopse.name,
        }
    return event.get_state_display()


@register.filter
def application_tone(state: str) -> Tone:
    """<c-badge> tone of an AccessApplication state."""
    return _APPLICATION_STATE_TONE.get(state, _FALLBACK_APPLICATION_TONE)
