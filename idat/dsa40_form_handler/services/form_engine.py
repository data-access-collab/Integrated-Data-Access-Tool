from __future__ import annotations

import json
import logging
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
from idat.dsa40_form_handler.services.questions import QuestionService
from idat.dsa40_form_handler.validation.mapping import QuestionMapper
from idat.dsa40_form_handler.validation.questionaire import Questionaire
from idat.dsa40_form_handler.validation.transform import (
    AnswerTransformer,
)
from idat.dsa40_wizard.forms import FormQuestion
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TransformResult:
    vlopse: Vlopse
    questionaire: Questionaire
    result: list[MappingResult]
    answers: dict[str, Any]
    targets: dict[str, VLOPSEQuestion]

    @property
    def form(self) -> dict[str, MappedAnswer]:
        # TODO: Errors should be none here..
        return {
            res.question_id: res
            if isinstance(res, MappedAnswer)
            else MappedAnswer(question_id=res.question_id, value=None)
            for res in self.result
        }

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
        return self.errors

    def result_form(self) -> list[FormQuestion]:
        return [
            FormQuestion(
                self.targets[r.question_id], self.targets[r.question_id].required
            )
            for r in self.result
        ]

    def state(self) -> dict[FormQuestion, Any]:
        return {t: self.results.get(key, None) for key, t in self.targets.items()}

    def values(self) -> dict[str, Any]:
        # FIXME: json.dump is hack to make other thingy happy
        return {
            r.question_id: json.dumps(r.value) if isinstance(r.value, dict) else r.value
            for r in self.result
            if isinstance(r, MappedAnswer)
        }


class FormService:
    def __init__(self) -> None:
        self.question_service = QuestionService()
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

    def build_questionaire(self, vlopse_qs: QuerySet[Vlopse]) -> Questionaire:
        targets = self.question_service.vlopse_questions_by_key(vlopse_qs)
        mapper = QuestionMapper(
            self.config_service.load_mapping(vlopse_qs),
            {key: question.required for key, question in targets.items()},
        )
        return Questionaire(
            mapper,
            self.question_service.unified_by_key(),
            targets,
        )

    def transform(
        self, questionaire: Questionaire, answers: dict[str, Answer]
    ) -> dict[Vlopse, TransformResult]:
        """Transforms the questionaire _greedily_ by applying all transformations
        defined for this VLOPSE."""
        # FIXME: To allow partially required answered question we only skip "completely"
        #  unanswered
        # questions. Partially answered questions are passed through so transformer can
        #  then fail.
        answered = answers
        configs = self.config_service.load(
            Vlopse.objects.filter(name__in=questionaire.vlopse)
        )
        result = {}
        for config in configs:
            vlopse = config.vlopse
            transformer = AnswerTransformer(
                questionaire.mapping.mapping,
                self.config_service.load_transformations(config),
            )
            targets = self.question_service.vlopse_questions_by_key(
                Vlopse.objects.filter(pk=vlopse.pk)
            )
            transformed = [
                MappingResult.model_validate(t) for t in transformer.map(answered)
            ]
            # a rule for a question the platform does not have (its questions not
            # reseeded after the mappings changed) is left out, not a crash
            unknown = [
                t.question_id for t in transformed if t.question_id not in targets
            ]
            if unknown:
                logger.warning(
                    "%s: mapping rules for unknown questions %s left out; "
                    "run manage.py load_questions",
                    vlopse.name,
                    ", ".join(unknown),
                )
            result[vlopse] = TransformResult(
                vlopse,
                questionaire,
                [t for t in transformed if t.question_id in targets],
                answers,
                targets,
            )
        return result
