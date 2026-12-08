from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from idat.core.forms.fields import AmountField
from idat.dsa40_form_handler.amounts import Amount, parse_amount


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("40000", Amount(Decimal(40000), "")),
        ("40,000", Amount(Decimal(40000), "")),
        ("40.000", Amount(Decimal(40000), "")),
        ("1.234.567,89", Amount(Decimal("1234567.89"), "")),
        ("1,234,567.89", Amount(Decimal("1234567.89"), "")),
        ("40,5", Amount(Decimal("40.5"), "")),
        ("40 000", Amount(Decimal(40000), "")),
        ("EUR 40,000", Amount(Decimal(40000), "EUR")),
        ("40.000 €", Amount(Decimal(40000), "EUR")),
        ("usd 12", Amount(Decimal(12), "USD")),
    ],
)
def test_amounts(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["", "about 40k", "40000 or 50000", "4O000", "Euro 40"])
def test_not_amounts(text):
    assert parse_amount(text) is None


def test_amount_field_normalises_the_number():
    assert AmountField().clean("40.000") == "40000"
    assert AmountField().clean("40,50") == "40.5"


@pytest.mark.parametrize("text", ["about 40k", "EUR 40000"])
def test_amount_field_rejects_text_and_currencies(text):
    with pytest.raises(ValidationError):
        AmountField().clean(text)
