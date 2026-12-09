from datetime import date  # noqa: TC003 (pydantic needs it at runtime)
from enum import StrEnum
from typing import Any, Literal, Self, TypedDict

from django.utils.formats import date_format
from django.utils.translation import ngettext
from pydantic import BaseModel, computed_field, model_validator


class PlatformMappingComplex(BaseModel):
    src: str | list[str]
    # None: the single source passes through unchanged (like a plain string mapping)
    operation: str | None = None
    # MAIN key -> what this platform question receives for that source when show_when
    # hid it; overrides DSAQuestion.when_hidden
    when_hidden: dict[str, str] = {}
    # the form asks this question once per entry of its source's list
    per_item: bool = False
    # map-options: our option -> the platform's ("*": anything else)
    value_map: dict[str, str] = {}
    # set-value: the text this question always gets
    value: str = ""
    # the entry questions this rule takes from a list source (Google G44: names)
    item_fields: list[str] = []
    # set when the MAIN question takes its options from each platform's form
    # (options_from "platform", e.g. accmod): this form's own type and options,
    # for the platform's field in the wizard
    input_type: str | None = None
    options: list[str] = []


PlatformMapping = str | PlatformMappingComplex


class FileUpload(TypedDict):
    name: str
    size: int
    type: str
    sha256: str


class Duration(BaseModel):
    """A period (make-duration): its start, and its end as a date or, when the answer
    wasn't one, as written (end_text, e.g. "until publication"). Exactly one of end
    and end_text is set.

    A value, not text: str() renders it in the active language, e.g.
    "15 January 2026 – 15 July 2027 (18 months)".
    """

    start: date
    end: date | None
    end_text: str | None

    @model_validator(mode="after")
    def _one_end(self) -> Self:
        if (self.end is None) == (self.end_text is None):
            msg = "Give either an end date or an end text."
            raise ValueError(msg)
        if self.end is not None and self.end < self.start:
            msg = f"End {self.end} is before start {self.start}"
            raise ValueError(msg)
        return self

    @computed_field
    @property
    def months(self) -> int | None:
        """The length in whole months (an unfinished month is not counted); None
        without an end date."""
        if self.end is None:
            return None
        months = (
            (self.end.year - self.start.year) * 12 + self.end.month - self.start.month
        )
        return months - 1 if self.end.day < self.start.day else months

    def __str__(self) -> str:
        start = date_format(self.start, "j F Y")
        if self.end is None:
            return f"{start} – {self.end_text}"
        length = ngettext("%(count)d month", "%(count)d months", self.months) % {
            "count": self.months
        }
        return f"{start} – {date_format(self.end, 'j F Y')} ({length})"


class Answer(BaseModel):
    question_id: str
    value: str | FileUpload | Any | None
    hidden: bool = False
    when_hidden: str | None = None

class MappingResult(BaseModel):
    question_id: str


class MappedAnswer(MappingResult):
    type: Literal["result"] = "result"
    value: str | Duration | FileUpload | None


class ErrorDetails(BaseModel):
    type: Literal["type_error", "value_error", "transformation_error"]
    loc: tuple[str, ...]
    message: str


class MappingError(MappingResult):
    type: Literal["error"] = "error"
    errors: list[ErrorDetails]


class Operator(StrEnum):
    """How a platform question's display condition tests another question's
    answer. Kept in step with mappings/tools/gt.py (CONDITION_OPS)."""

    eq = "eq"
    neq = "neq"
    in_ = "in"  # the answer is one of value (a list)
    not_in = "not_in"
    contains = "contains"  # a multi-select answer includes value
    not_contains = "not_contains"
    answered = "answered"  # no value
    empty = "empty"


LIST_OPERATORS = {Operator.in_, Operator.not_in}
NO_VALUE_OPERATORS = {Operator.answered, Operator.empty}


class Condition(BaseModel):
    """One display condition of a platform question (all of them must hold)."""

    question_id: str
    operator: Operator
    value: str | list[str] = ""

    @model_validator(mode="after")
    def _value_fits_operator(self) -> Self:
        if self.operator in LIST_OPERATORS:
            if not isinstance(self.value, list) or not self.value:
                msg = f"{self.operator} needs a non-empty list of values"
                raise ValueError(msg)
        elif self.operator in NO_VALUE_OPERATORS:
            if self.value:
                msg = f"{self.operator} takes no value"
                raise ValueError(msg)
        elif not isinstance(self.value, str):
            msg = f"{self.operator} needs one value"
            raise ValueError(msg)
        return self
