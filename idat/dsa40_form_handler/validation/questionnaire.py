from typing import TYPE_CHECKING, Any, NamedTuple

from idat.dsa40_form_handler.form_field_types import PlatformSpecific
from idat.dsa40_form_handler.models import InputType
from idat.dsa40_wizard.forms import FormQuestion

if TYPE_CHECKING:
    from django.db.models import QuerySet

    from idat.dsa40_form_handler.models import DSAQuestion, VLOPSEQuestion
    from idat.dsa40_form_handler.validation.mapping import QuestionMapper
    from idat.vlopse.models import Vlopse


class QuestionIDPlusRequired(NamedTuple):
    """The key of a question + whether it's required or not"""

    question: str
    required: bool


class Questionnaire:
    """The DSA questions to ask for a set of VLOPSEs. Built once per request
    and then queried."""

    # TODO: Could this be merged with the questions form in dsa40_wizard/forms.py?
    def __init__(
        self,
        vlopse: QuerySet[Vlopse],
        mapping: QuestionMapper,
        sources: dict[str, DSAQuestion],
        targets: dict[str, VLOPSEQuestion],
    ) -> None:
        self.vlopse = vlopse
        self.mapping = mapping
        self.sources = sources
        self.targets = targets

    def is_required(self, dsa_question: DSAQuestion) -> bool:
        return self.mapping.is_required(dsa_question.key)

    def dsa_questions_dict(self) -> dict[str, FormQuestion]:
        return {
            unified.question: FormQuestion(
                self.sources[unified.question], unified.required
            )
            for unified in self.compute_requirement_dependency()
        }

    def questions_for(self, vlopse: Vlopse) -> list[VLOPSEQuestion]:
        return [t for t in self.targets.values() if t.vlopse == vlopse]

    def compute_requirement_dependency(self) -> list[QuestionIDPlusRequired]:
        result: list[QuestionIDPlusRequired] = []
        for dsa_key, required in self.mapping.required.items():
            result.append(QuestionIDPlusRequired(dsa_key, required))
        return result

    def form_questions(self) -> list[FormQuestion]:
        """Returns a tuple linking a DSAQuestion to its required state.
        Note that only questions are returned that relate to the VLOPSE questions.
        DSA questions that have no impact on any of the VLOPSE questions are
        not contained.
        Platform Specific Questions are resolved and appended as well.
        """
        mapped = [
            FormQuestion(self.sources[unified.question], unified.required)
            for unified in self.compute_requirement_dependency()
            if self.sources[unified.question].input_type != InputType.PLATFORM_SPECIFIC
        ]

        platform_specific = []
        for source in self.sources.values():
            maybe_specific = self.platform_questions(source)
            if not len(maybe_specific):
                continue
            platform_specific.append(
                FormQuestion(
                    source,
                    required=any(q.required for q in maybe_specific),
                    platform_questions=maybe_specific,
                )
            )
        mapped.extend(platform_specific)
        return mapped

    def platform_questions(self, source: DSAQuestion) -> list[VLOPSEQuestion]:
        """The questions the selected VLOPSEs ask for a platform-specific question.
        If the VLOPSEQuestion doesnt exist its skipped."""
        # TODO: Validate or warn
        config = source.parsed_config
        if not isinstance(config, PlatformSpecific):
            return []
        vlopse_qs = config.questions

        questions = []
        for vlopse in self.vlopse:
            if vlopse.pk not in vlopse_qs:
                continue
            question = self.targets.get(vlopse_qs[vlopse.pk])
            if question is None or question.vlopse_id != vlopse.pk:
                continue
            questions.append(question)
        return questions

    def platform_sources(self, vlopse: Vlopse) -> dict[str, str]:
        return {
            question.key: source.key
            for source in self.sources.values()
            for question in self.platform_questions(source)
            if question.vlopse_id == vlopse.pk
        }

    @property
    def texts(self) -> dict[str, str]:
        return {key: q.text for key, q in self.targets.items()}

    def __repr__(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"Questionnaire {self.mapping}"

    def validate_dsa_questions(self, answers: dict[str, Any]) -> dict[str, str]:
        # TODO: this should be called be the fields
        result: dict[str, str] = {}
        for question_id, value in answers.items():
            question = self.sources[question_id]

            is_required = self.is_required(question)

            if is_required and (value is None or value == ""):
                # TODO: "is unanswered hier"
                result[question_id] = "None or empty string not allowed"
                continue
            config = question.parsed_config

            if config and value is not None:
                error = config.validate_answer(value)
                if error:
                    result[question_id] = error
        return result


# TODO(beta): fix call sites
Questionaire = Questionnaire
