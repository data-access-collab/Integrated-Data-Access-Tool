"""Money amounts as researchers type them ("40,000", "40.000", "40000,50"): one
number, optionally with a currency (an ISO 4217 code or €, $, £).

The wizard's amount field takes the number only, and stores it normalised
("40000"); the currency is a question of its own beside it (a funding source's
funding-currency, EUR first and so preselected). Mapping operations
(APPLE-funding-calc) read the amount back with parse_amount.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP"}
_NUMBER = re.compile(r"\d[\d.,' ]*")
_CURRENCY = re.compile(r"^(?:[A-Z]{3}|[€$£])$")


class Amount(NamedTuple):
    value: Decimal
    currency: str  # ISO 4217 code, or "" when none was given

    def __str__(self) -> str:
        number = format(self.value.normalize(), "f")
        return f"{number} {self.currency}" if self.currency else number


def _number(raw: str) -> Decimal | None:
    raw = raw.strip().replace(" ", "").replace("'", "")
    if "," in raw and "." in raw:  # the later one is the decimal mark
        dec = "," if raw.rfind(",") > raw.rfind(".") else "."
        raw = raw.replace("." if dec == "," else ",", "").replace(",", ".")
    elif raw.count(",") == 1 and len(raw.split(",")[1]) != 3:  # noqa: PLR2004
        raw = raw.replace(",", ".")  # 40,5: a decimal comma
    elif raw.count(".") == 1 and len(raw.split(".")[1]) == 3:  # noqa: PLR2004
        raw = raw.replace(".", "")  # 40.000: a thousands point
    else:
        raw = raw.replace(",", "")
        if raw.count(".") > 1:
            raw = raw.replace(".", "")
    raw = raw.rstrip(".")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def parse_amount(text: str) -> Amount | None:
    """The amount in a text, or None if it isn't one number with an optional
    currency in front or behind."""
    text = (text or "").strip()
    numbers = _NUMBER.findall(text)
    if len(numbers) != 1:
        return None
    value = _number(numbers[0])
    if value is None or value < 0:
        return None
    rest = _NUMBER.sub(" ", text).strip()
    currency = rest.upper()
    if currency and not _CURRENCY.match(currency):
        return None
    return Amount(value, SYMBOLS.get(currency, currency))
