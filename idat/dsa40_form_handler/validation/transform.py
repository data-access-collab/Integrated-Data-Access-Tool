from typing import TYPE_CHECKING

from idat.dsa40_form_handler.schema import (
    Answer,
    MappedAnswer,
    MappingError,
    PlatformMapping,
)

from .mapping import Mapping, QuestionMapping, hydrate_mapping
from .operator import (
    AbstractOperator,
    NoopOperator,
    OperatorExecutionError,
    hydrate_operator,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


class OperatorValidationError(Exception):
    def __init__(self, message: str, loc: tuple[str, ...]) -> None:
        super().__init__({"message": message, "loc": loc})


class ValidationErrors(ExceptionGroup):
    def derive(self, excs: Sequence[Exception]) -> ValidationErrors:
        return ValidationErrors(self.message, excs)


class TransformationError(Exception):
    def __init__(
        self, message: str, loc: tuple[str, ...], inputs: list[str], cause: str
    ) -> None:
        super().__init__(
            {"message": message, "loc": loc, "inputs": inputs, "cause": cause}
        )


def is_entries(value: object) -> bool:
    """Whether an answer is a list question's entries (one dict per entry)."""
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(e, dict) for e in value)
    )


def entry_lines(entries: list[dict], fields: list[str]) -> list[str]:
    """Each entry as one line: the answers to `fields` (all its answers when
    empty), in that order, joined by " · " ("Ada Lovelace · Uni Example")."""
    lines = []
    for entry in entries:
        keys = fields or list(entry)
        parts = [str(entry[k]).strip() for k in keys if str(entry.get(k) or "").strip()]
        if parts:
            lines.append(" · ".join(parts))
    return lines


class Transformation:
    mapping: Mapping
    operator: AbstractOperator
    # DSA key -> what this platform question receives when show_when hid that
    # question; overrides DSAQuestion.when_hidden (see fill_hidden)
    when_hidden: dict[str, str]
    # the entry questions the rule takes from a list source (MappingRule.item_fields)
    item_fields: list[str]

    def __init__(
        self,
        mapping: Mapping,
        operator: AbstractOperator,
        when_hidden: dict[str, str] | None = None,
        item_fields: list[str] | None = None,
    ) -> None:
        self.mapping = mapping
        self.operator = operator
        self.when_hidden = when_hidden or {}
        self.item_fields = item_fields or []

    @classmethod
    def from_raw(cls, key: str, tgt: PlatformMapping) -> Transformation:
        operator = hydrate_operator(tgt)
        mapping = hydrate_mapping(key, tgt)
        when_hidden = {} if isinstance(tgt, str) else tgt.when_hidden
        item_fields = [] if isinstance(tgt, str) else tgt.item_fields
        return cls(mapping, operator, when_hidden, item_fields)

    @property
    def vlopse_id(self) -> str:
        return self.mapping.vlopse_id

    @classmethod
    def from_raw(cls, key: str, target: PlatformMapping) -> Transformation:
        operator = hydrate_operator(target)
        mapping = hydrate_mapping(key, target)
        return cls(mapping, operator)

    @property
    def vlopse_id(self) -> str:
        return self.mapping.vlopse_id

    def validate_args(self, args: list[Answer]) -> None:
        missing = [
            dsa_question
            for dsa_question in self.mapping.dsa_ids
            if dsa_question not in [a.question_id for a in args] and self.mapping
        ]

        if missing:
            es = [
                OperatorValidationError(message="missing required argument", loc=(m,))
                for m in missing
            ]
            msg = "missing arguments for {vlopse_question_id}"
            raise ValidationErrors(msg, es)

    def operator_input(self, value: object, *, alone: bool) -> object:
        """A list answer as the operator takes it: its entries for operators that
        read them, else one line per entry (entry_lines): a list of lines for an
        operator that joins them, the lines joined by line breaks otherwise."""
        if self.operator.takes_entries or not is_entries(value):
            return value
        lines = entry_lines(value, self.item_fields)
        if alone and not isinstance(self.operator, NoopOperator):
            return lines
        return "\n".join(lines)

    def transform(self, args: list[Answer]) -> str:
        try:
            if len(args) == 1:
                result = self.operator.apply(
                    self.operator_input(args[0].value, alone=True)
                )
            else:
                result = self.operator.apply(
                    [self.operator_input(a.value, alone=False) for a in args]
                )
        except OperatorExecutionError as e:
            cause = e.args[0]
            loc = tuple([a.question_id for a in args])
            raise TransformationError(
                message="transformation failed",
                inputs=cause["inputs"],
                loc=loc,
                cause=cause["message"],
            ) from e
        return result


def fill_hidden(answer: Answer, overrides: dict[str, str]) -> Answer:
    """What a platform question receives for an answer its show_when rule hid: the
    mapping's override for that question, else the question's when_hidden, else
    nothing (the answer unchanged). Answers that were asked stay as they are, also
    when empty."""
    if not answer.hidden:
        return answer
    value = overrides.get(answer.question_id, answer.when_hidden)
    return answer if value is None else answer.model_copy(update={"value": value})


class AnswerTransformer:
    """Functional object grouping functions to get from a DSAAnswer
    to a VLOPSE Answer based on a Mapping."""

    mapping: QuestionMapping
    transformations: Iterable[Transformation]

    def __init__(
        self, mapping: QuestionMapping, transformations: Iterable[Transformation]
    ) -> None:
        self.mapping = mapping
        self.transformations = transformations

    def check_required_are_present(self, mapping: Mapping, args: list[Answer]) -> None:

        missing = [
            dsa_question
            for dsa_question in mapping.dsa_ids
            if dsa_question not in [a.question_id for a in args]
        ]

        if missing:
            es = [
                OperatorValidationError(message="missing required argument", loc=(m,))
                for m in missing
            ]
            msg = "missing arguments for {vlopse_question_id}"
            raise ValidationErrors(msg, es)

    def transform(
        self, answers: list[Answer], mapper: Mapping, op: AbstractOperator
    ) -> MappedAnswer:
        transformation = Transformation(mapper, op)
        self.check_required_are_present(mapper, answers)

        output = transformation.transform(answers)
        return MappedAnswer(question_id=mapper.vlopse_id, value=output)

    def transform_safe(
        self, answers: dict[str, Answer], transformation: Transformation
    ) -> MappingError | MappedAnswer:
        question_id = transformation.vlopse_id

        # in the rule's src order: operators get positional values, and the mapping
        # defines their slots by position (make-duration: start, end). Answers that
        # show_when hid get their when_hidden value (or the mapping's override)
        # before they are checked and transformed
        args = [
            fill_hidden(answers[q_id], transformation.when_hidden)
            for q_id in transformation.mapping.dsa_ids
            if q_id in answers
        ]
        try:
            self.check_required_are_present(transformation.mapping, args)
            output = transformation.transform(args)
            answer = MappedAnswer(question_id=question_id, value=output)
        except ValidationErrors as e:
            errors = [
                {
                    "type": "type_error",
                    "loc": (question_id, *err.args[0]["loc"]),
                    "message": err.args[0]["message"],
                }
                for err in e.exceptions
            ]
            answer = MappingError(question_id=question_id, errors=errors)
        except TransformationError as e:
            e = e.args[0]
            loc = e["loc"]
            errors = [
                {
                    "type": "type_error",  # TODO: this could be more specific?
                    "loc": loc,
                    "message": e["message"],
                    "input": e["inputs"],
                },
                {
                    "type": "transformation_error",
                    "loc": (question_id,),
                    "message": e["cause"],
                },
            ]
            return MappingError(question_id=question_id, errors=errors)

        return answer

    def map(self, answers: dict[str, Answer]) -> list[MappedAnswer | MappingError]:
        # FIXME: The hydration may be unnecessary now that QuestionMapper exists.
        result = []
        for transformation in self.transformations:
            res = self.transform_safe(answers, transformation)
            # Todo, separate errors and successes and return separately
            result.append(res)
        return result
