from functools import cached_property

from django import forms
from django.forms.widgets import Input
from django.utils.choices import flatten_choices
from django.utils.formats import localize
from django.utils.translation import gettext as _

# UI library component per widget class, rendered by templates/forms/field.html.
WIDGET_COMPONENTS: dict[type[forms.Widget], str] = {
    forms.HiddenInput: "hidden",
    forms.Textarea: "textarea",
    forms.CheckboxInput: "checkbox",
    forms.DateInput: "date",
    # no component yet: native widget inside <c-field-layout>
    forms.DateTimeInput: "fallback",
    forms.TimeInput: "fallback",
    forms.CheckboxSelectMultiple: "multi-select",
    forms.SelectMultiple: "multi-select",
    forms.NullBooleanSelect: "yes-no",
    forms.Select: "select",
    forms.FileInput: "file-plain",
    forms.PasswordInput: "password",
    # text, email, url, number, search … (c-text-field reads input_type)
    Input: "text",
}


def widget_component(widget: forms.Widget) -> str:
    """The UI component that renders a widget.

    A widget names its own with a `ui_component` attribute;
    otherwise WIDGET_COMPONENTS decides; "fallback" without a match.
    """
    if component := getattr(widget, "ui_component", None):
        return component
    for cls in type(widget).__mro__:
        if cls in WIDGET_COMPONENTS:
            return WIDGET_COMPONENTS[cls]
    return "fallback"


class IdatBoundField(forms.BoundField):
    """BoundField of every form (set globally by IdatFormRenderer)."""

    @property
    def component(self) -> str:
        """Which field component renders this field (see templates/forms/field.html)."""
        return widget_component(self.field.widget)

    @cached_property
    def entry_forms(self) -> list:
        """A list question's entries, one form each (dsa40_wizard.lists.ListField);
        [] for other fields."""
        if not hasattr(self.field, "entry_forms"):
            return []
        return self.field.entry_forms(self)

    @cached_property
    def blank_entry_form(self) -> object:
        """The empty entry a list question's "Add" copies, or None."""
        if not hasattr(self.field, "blank_form"):
            return None
        return self.field.blank_form(self)

    @property
    def help_tip(self) -> str:
        """Help-panel tip id of the field (`help_tip` attribute on the form field),
        or "". <c-field-layout> shows a help icon that opens the tip."""
        return getattr(self.field, "help_tip", "")

    @property
    def client_messages(self) -> dict[str, str]:
        """The field's error messages for checks in the browser (liveValidation):
        "required", and "invalid" from the field or else from its validator.
        Missing keys are left out, so <c-field-layout> can write them as
        data-msg-* attributes."""
        invalid = self.field.error_messages.get("invalid")
        if invalid is None:
            invalid = next(
                (
                    v.message
                    for v in self.field.validators
                    if getattr(v, "code", None) == "invalid"
                ),
                None,
            )

        messages = {
            "required": self.field.error_messages.get("required"),
            "invalid": invalid,
        }
        return {key: str(text) for key, text in messages.items() if text}

    @property
    def display_value(self) -> object:
        """The answer as a person reads it, for read-only views: choice labels
        instead of values, Yes / No for booleans, localized dates and numbers.

        Uses cleaned_data once the form is validated, else the raw value. Empty
        answers stay empty (None, "", []), so templates can use |default:"—".
        """
        data = getattr(self.form, "cleaned_data", {})
        value = data[self.name] if self.name in data else self.value()
        if value in (None, "", [], ()):
            return value
        if isinstance(value, bool):
            return _("Yes") if value else _("No")

        values = value if isinstance(value, (list, tuple)) else [value]
        choices = getattr(self.field, "choices", None)
        labels = {str(k): v for k, v in flatten_choices(choices)} if choices else {}
        shown = [str(labels.get(str(v), localize(v))) for v in values]
        return ", ".join(shown) if isinstance(value, (list, tuple)) else shown[0]
