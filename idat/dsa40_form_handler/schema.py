from enum import StrEnum
from typing import Any, Literal, TypedDict


from pydantic import BaseModel, model_validator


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
    # the most entries the platform accepts from its list source
    max_items: int | None = None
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


class Answer(BaseModel):
    question_id: str
    value: str | FileUpload | Any | None
    hidden: bool = False
    when_hidden: str | None = None


class MappingResult(BaseModel):
    question_id: str


class MappedAnswer(MappingResult):
    type: Literal["result"] = "result"
    value: str | FileUpload | tuple[str | FileUpload | None, ...] | None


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


class AppliesIf(BaseModel):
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
