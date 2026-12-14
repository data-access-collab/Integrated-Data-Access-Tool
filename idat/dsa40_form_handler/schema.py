from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class PlatformMappingComplex(BaseModel):
    src: str | list[str]
    operation: str


PlatformMapping = str | PlatformMappingComplex


class Answer(BaseModel):
    question_id: str
    value: str | list[str] | None


class MappingResult(BaseModel):
    question_id: str


class MappedAnswer(MappingResult):
    type: Literal["result"] = "result"
    value: str | None


class ErrorDetails(BaseModel):
    type: Literal["type_error", "value_error", "transformation_error"]
    loc: tuple[str, ...]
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
