from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class PlatformMappingComplex(BaseModel):
    src: str | list[str]
    # None: the single source passes through unchanged (like a plain string mapping)
    operation: str | None = None
    # MAIN key -> what this platform question receives for that source when show_when
    # hid it; overrides DSAQuestion.when_hidden
    when_hidden: dict[str, str] = {}


PlatformMapping = str | PlatformMappingComplex


class Answer(BaseModel):
    question_id: str
    value: str | None
    # the question was not asked (show_when hid it); `when_hidden` is what platforms
    # receive then unless their mapping overrides it (None: nothing)
    hidden: bool = False
    when_hidden: str | None = None


class MappingResult(BaseModel):
    question_id: str


class MappedAnswer(MappingResult):
    type: Literal["result"] = "result"
    value: str


class ErrorDetails(BaseModel):
    type: Literal["type_error", "value_error"]
    loc: list[str]
    message: str


class MappingError(MappingResult):
    type: Literal["error"] = "error"
    errors: list[ErrorDetails]


class Operator(StrEnum):
    eq = "eq"
    neq = "neq"


class Condition(BaseModel):
    question_id: str
    operator: Operator
    value: str
