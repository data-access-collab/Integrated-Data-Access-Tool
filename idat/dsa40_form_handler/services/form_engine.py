from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from warnings import deprecated

from pycountry import countries

from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import (
    Answer,
    ErrorDetails,
    MappedAnswer,
    MappingError,
    MappingResult,
)
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_form_handler.validation.mapping import QuestionMapper
from idat.dsa40_form_handler.validation.questionnaire import Questionnaire
from idat.dsa40_form_handler.validation.transform import AnswerTransformer
from idat.dsa40_wizard.forms import FormQuestion

if TYPE_CHECKING:
    from django.db.models import QuerySet

    from idat.vlopse.models import Vlopse


@dataclass(frozen=True, slots=True)
class TransformResult:
    """Represent the result of a transformation"""

    vlopse: Vlopse
    questionnaire: Questionnaire
    result: list[MappingResult]
    answers: dict[str, Any]
    targets: dict[str, VLOPSEQuestion]

    @property
    def form_initials(self) -> dict[str, MappedAnswer]:
        """Create a dict vlopse_question_id => MappedAnswer based on
        the current state. All failures are shadowed with `None`"""

        return {
            res.question_id: res
            if isinstance(res, MappedAnswer)
            else MappedAnswer(question_id=res.question_id, value=None)
            for res in self.result
        }

    def zip(self) -> list[tuple[VLOPSEQuestion, MappingResult]]:
        return [(self.targets[key], res) for key, res in self.results.items()]

    def ancestors(self, question: VLOPSEQuestion) -> list[DSAQuestion]:
        dsa_ids = self._ancestors(question)
        return DSAQuestion.objects.filter(key__in=dsa_ids)

    def _ancestors(self, question: VLOPSEQuestion) -> list[str]:
        for lss in self.questionnaire.mapping.mapping._vlopse2mappings.values():  # noqa: SLF001
            for mapping in lss:
                if mapping.vlopse_id == question.key:
                    return mapping.dsa_ids

        return []

    @property
    def results(self) -> dict[str, MappingResult]:
        return {result.question_id: result for result in self.result}

    @property
    def errors(self) -> dict[str, list[ErrorDetails]]:
        return {
            result.question_id: result.errors
            for result in self.result
            if isinstance(result, MappingError)
        }

    @property
    def mapping_errors(self) -> dict[str, list[ErrorDetails]]:
        # FIXME: unused
        return self.errors

    def result_form(self) -> list[FormQuestion]:
        return [
            FormQuestion(
                self.targets[r.question_id], self.targets[r.question_id].required
            )
            for r in self.result
        ]

    def _state(self, question: VLOPSEQuestion) -> MappedAnswer | None:
        result = self.results.get(question.key)
        if isinstance(result, MappedAnswer):
            return result
        if isinstance(result, MappingError):
            return MappedAnswer(question_id=result.question_id, value=None)
        return None

    def state(self) -> dict[VLOPSEQuestion, MappedAnswer | None]:
        """Reflects the current state of the questionaire in respect to the vlopse.
        This means:
          unanswered question -> ""
          error in transformation -> None
          answered question with successful transformation -> $value
        """
        return {t: self._state(t) for key, t in self.targets.items()}

    def zipped_state(self) -> list[tuple[VLOPSEQuestion, MappedAnswer | None]]:
        return [(key, res) for key, res in self.state().items()]

    def values(self) -> dict[str, Any]:
        # FIXME: json.dump is hack to make other thingy happy
        # UNUSED AGAIN
        return {
            r.question_id: json.dumps(r.value) if isinstance(r.value, dict) else r.value
            for r in self.result
            if isinstance(r, MappedAnswer)
        }


class FormService:
    def __init__(self) -> None:
        self.config_service = ConfigService()

    @deprecated("Use the django form and its fields instead")
    def compute_options(self, question: DSAQuestion) -> list[str]:
        # TODO: think this should go to mapper and check dependent questions
        options = []
        if question.input_type == InputType.ISO_3166_1:
            options = [c.name for c in countries]
        if question.input_type in {InputType.SELECTION, InputType.MULTI_SELECT}:
            return question.config["options"]
        return options

    def build_questionnaire(self, vlopse_qs: QuerySet[Vlopse]) -> Questionnaire:
        targets = {
            question.key: question
            for question in VLOPSEQuestion.objects.filter(
                vlopse__in=vlopse_qs
            ).select_related("vlopse")
        }
        mapper = QuestionMapper(
            self.config_service.load_mapping(vlopse_qs),
            {key: question.required for key, question in targets.items()},
        )
        return Questionnaire(
            vlopse_qs,
            mapper,
            {question.key: question for question in DSAQuestion.objects.all()},
            targets,
        )

    def platform_answers(
        self, questionnaire: Questionnaire, vlopse: Vlopse, answers: dict[str, Answer]
    ) -> dict[str, MappedAnswer]:
        """The answers given directly to VLOPSE questions in platform-specific groups"""
        result = {}
        for key in questionnaire.platform_sources(vlopse):
            if key not in answers:
                continue
            result[key] = MappedAnswer(question_id=key, value=answers[key].value)
        return result

    def transform_answers(
        self, questionnaire: Questionnaire, answers: dict[str, Answer]
    ) -> dict[Vlopse, TransformResult]:
        """Transforms the questionnaire _greedily_ by applying all transformations
        defined for this VLOPSE. Answers to its platform-specific questions are
        passed through"""
        # Unsure if this should completely pass form engine or if its fine to define
        # the "passing through" here.
        # FIXME: To allow partially required answered question we only skip "completely"
        #  unanswered
        # questions. Partially answered questions are passed through so transformer can
        #  then fail.
        answered = answers
        configs = self.config_service.load(questionnaire.vlopse)
        result = {}
        for config in configs:
            vlopse = config.vlopse
            transformer = AnswerTransformer(
                questionnaire.mapping.mapping,
                self.config_service.load_transformations(config),
            )
            transformed = [
                MappingResult.model_validate(t) for t in transformer.map(answered)
            ]
            pass_through = self.platform_answers(questionnaire, vlopse, answered)
            transformed = [t for t in transformed if t.question_id not in pass_through]
            transformed.extend(pass_through.values())
            result[vlopse] = TransformResult(
                vlopse,
                questionnaire,
                transformed,
                answers,
                {
                    question.key: question
                    for question in VLOPSEQuestion.objects.filter(vlopse=vlopse)
                },
            )
        return result
