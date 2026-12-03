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


class Transformation:
    mapping: Mapping
    operator: AbstractOperator

    def __init__(self, mapping: Mapping, operator: AbstractOperator) -> None:
        self.mapping = mapping
        self.operator = operator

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

    def transform(self, args: list[Answer]) -> str:
        try:
            if len(args) == 1:
                result = self.operator.apply(args[0].value)
            else:
                result = self.operator.apply([a.value for a in args])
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

        args = [
            answer
            for q_id, answer in answers.items()
            if q_id in transformation.mapping.dsa_ids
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
