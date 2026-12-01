from __future__ import annotations

from typing import Any, ClassVar

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from idat.core.forms.widgets import TileRadioSelect
from idat.dsa40_applications.models import AccessCase, CaseEvent, Communication
from idat.dsa40_applications.service import log_communication
from idat.dsa40_applications.states import changes_state

RECEIVED = Communication.MessageDirection.RECEIVED
SENT = Communication.MessageDirection.SENT
Received = Communication.ReceivedType
Sent = Communication.SentType


# Tile descriptions of the message types (TileRadioSelect)
RECEIVED_TYPE_DESCRIPTIONS = {
    Received.INQUIRY_RESPONSE: _("The platform answered a question you asked."),
    Received.SUBMISSION_CONFIRMATION: _(
        "The platform confirmed it received your application."
    ),
    Received.INFO_REQUEST: _("The platform asked for more information or changes."),
    Received.REJECTION: _("The platform turned down your application."),
    Received.GRANT: _("The platform granted you access to the data."),
    Received.MODIFICATION_GRANT: _(
        "The platform accepted the modifications you asked for."
    ),
    Received.MODIFICATION_REJECTION: _(
        "The platform turned down the modifications you asked for. "
    ),
    Received.OTHER: _(
        "E.g. a reminder or a clarification. The status of your case hasn't changed."
    ),
}

SENT_TYPE_DESCRIPTIONS = {
    Sent.SUBMISSION: _("You sent your application to the platform."),
    Sent.INFO_RESPONSE: _("You answered the platform's request for more information."),
    Sent.INQUIRY: _("You asked the platform something, e.g. when it will decide."),
    Sent.APPEAL: _("You appealed the platform decision."),
    Sent.MODIFICATION_REQUEST: _("You asked to change the access you were granted."),
    Sent.WITHDRAWAL: _("You withdrew your application."),
    Sent.OTHER: _("Any other message. The status of your case hasn't changed."),
}


class CommunicationForm(forms.Form):
    """Logs a message exchanged with the platform
    (access_case/partials/_log_event_dialog.html). save() records it with
    service.log_communication.

    Built on the following models:
    - AccessCase (for has_application)
    - CaseEvent (event_type, note)
    - Communication (message_direction, message_type, message, upload,
      message_withheld)
    """

    message_direction = forms.ChoiceField(
        label=_("What do you want to log?"),
        choices=[
            (RECEIVED, _("A message I <b>received from the platform</b>")),
            (SENT, _("A message I <b>sent to the platform</b>")),
        ],
        widget=TileRadioSelect(
            html_labels=True, icons={RECEIVED: "inbox", SENT: "send"}
        ),
    )

    # Maps to Communication.message_type;
    #  only the one matching the direction is required, see __init__()
    received_type = forms.ChoiceField(
        label=_("What kind of message did you receive?"),
        choices=Received.choices,
        widget=TileRadioSelect(descriptions=RECEIVED_TYPE_DESCRIPTIONS),
        required=False,
    )
    sent_type = forms.ChoiceField(
        label=_("What kind of message did you send?"),
        choices=Sent.choices,
        widget=TileRadioSelect(descriptions=SENT_TYPE_DESCRIPTIONS),
        required=False,
    )
    # The type question of each direction
    TYPE_FIELDS: ClassVar = {RECEIVED: "received_type", SENT: "sent_type"}

    # The dialog swaps the date's label with the direction
    DATE_LABELS: ClassVar = {
        RECEIVED: _("Date you received the message"),
        SENT: _("Date you sent the message"),
    }
    event_date = forms.DateField(
        label=DATE_LABELS[RECEIVED], initial=timezone.localdate
    )

    message = forms.CharField(
        label=_("Paste the message"), widget=forms.Textarea, required=False
    )

    upload = forms.FileField(
        label=_("…or upload the e-mail (.eml, .msg, PDF)"), required=False
    )

    # Shown only while there is no message: an empty message needs this ticked
    message_withheld = forms.BooleanField(
        label=_("I don't want to record the message"), required=False
    )

    note = forms.CharField(
        label=_("Note (optional)"),
        help_text=_("Anything noteworthy outside of the message you want to record."),
        widget=forms.Textarea,
        required=False,
    )

    def __init__(self, *args, has_application: bool = True, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.has_application = has_application  # from related AccessCase

        # Only the type question of the chosen direction is asked, so only it is
        # required (runs before validation: the form gets its data here)
        direction = self.data.get(self.add_prefix("message_direction"))
        if direction in self.TYPE_FIELDS:
            self.fields[self.TYPE_FIELDS[direction]].required = True

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean()

        type_field = self.TYPE_FIELDS.get(cleaned_data.get("message_direction"))
        message_type = cleaned_data.get(type_field) if type_field else None

        # Types that change the application state need an application to change
        if message_type and changes_state(message_type) and not self.has_application:
            self.add_error(type_field, _("This case has no application yet."))
        cleaned_data["message_type"] = message_type

        # The message must be pasted, uploaded or both, unless the researcher chose
        # not to record it; with a message, a ticked (hidden) checkbox is ignored
        if cleaned_data.get("message") or cleaned_data.get("upload"):
            cleaned_data["message_withheld"] = False
        elif not cleaned_data.get("message_withheld"):
            self.add_error("message", _("Paste the message or upload the e-mail."))
        return cleaned_data

    def save(self, case: AccessCase) -> CaseEvent:
        # TODO: scaffold — the upload is not saved yet
        return log_communication(
            case,
            event_date=self.cleaned_data["event_date"],
            message_direction=self.cleaned_data["message_direction"],
            message_type=self.cleaned_data["message_type"],
            message=self.cleaned_data["message"],
            message_withheld=self.cleaned_data["message_withheld"],
            note=self.cleaned_data["note"],
        )
