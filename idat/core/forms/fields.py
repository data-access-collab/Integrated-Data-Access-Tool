import pycountry
from django import forms
from django.utils.translation import gettext_lazy as _

from idat.core.forms.widgets import CountrySelect, YesNoWidget
from idat.dsa40_form_handler.amounts import parse_amount

# COUNTRY FIELD ----------------------------------------------------------------

TOP_COUNTRIES = ["DE", "CH", "NL"]


def country_choices() -> list[tuple]:
    """Choices for a country ChoiceField (<c-country-select>): ISO 3166-1 alpha-2 codes

    An empty option first, so nothing is pre-selected, then TOP_COUNTRIES and all
    countries alphabetically. Nested lists render as <optgroup>.
    """
    names = {c.alpha_2: c.name for c in pycountry.countries}
    top = [(code, names[code]) for code in TOP_COUNTRIES]
    rest = sorted(
        ((code, name) for code, name in names.items() if code not in TOP_COUNTRIES),
        key=lambda item: item[1],
    )
    return [
        ("", "Select a country…"),
        ("---", top),
        ("All countries", rest),
    ]


def country_field() -> forms.ChoiceField:
    return forms.ChoiceField(
        choices=country_choices(), required=True, widget=CountrySelect
    )


# YES-NO FIELD -----------------------------------------------------------------


class YesNoField(forms.ChoiceField):
    """A Yes / No selection, shown as a Yes-No Toggle (<c-yes-no-toggle>).

    The toggle submits "true" / "false"; the answer stays "Yes" / "No", like
    the selection the question configures.
    """

    CHOICES = [("Yes", "Yes"), ("No", "No")]

    widget = YesNoWidget

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("choices", self.CHOICES)
        super().__init__(**kwargs)

    def to_python(self, value: object) -> str:
        value = super().to_python(value)
        return {"true": "Yes", "false": "No"}.get(value, value)


# AMOUNT FIELD -----------------------------------------------------------------


class AmountField(forms.CharField):
    """A money amount: a number ("40,000", "40.000", "40000,50"). Cleans to the
    normalised form "40000" (idat.dsa40_form_handler.amounts), which mapping
    operations read back. The currency is a question of its own beside it.
    A text field (<c-text-field>) with a decimal keyboard: "40.000" and "40,5"
    aren't valid in a number input."""

    default_error_messages = {  # noqa: RUF012
        "invalid": _("Enter an amount as a number, e.g. 40000."),
        "currency": _("Enter only the number: choose the currency beside it."),
    }

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.widget.attrs.setdefault("inputmode", "decimal")
        self.widget.attrs.setdefault("placeholder", _("e.g. 40000"))

    def clean(self, value: str) -> str:
        value = super().clean(value)
        if value in self.empty_values:
            return value
        amount = parse_amount(value)
        if amount is None:
            raise forms.ValidationError(self.error_messages["invalid"], code="invalid")
        if amount.currency:
            raise forms.ValidationError(
                self.error_messages["currency"], code="currency"
            )
        return str(amount)
