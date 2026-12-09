from typing import TYPE_CHECKING, Any, NamedTuple
from warnings import deprecated

from django.db.models import QuerySet

from idat.dsa40_wizard.forms import FormQuestion
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import DSAQuestion, VLOPSEQuestion
    from idat.dsa40_form_handler.validation.mapping import QuestionMapper


class QuestionIDPlusRequired(NamedTuple):
    """The key of a question + whether it's required or not"""

    question: str
    required: bool


class Questionaire:
    """The DSA questions to ask for a set of VLOPSEs. Built once per request
    and then queried."""

    # TODO: Could this be merged with the questions form in dsa40_wizard/forms.py?
    def __init__(
        self,
        vlopse_qs: QuerySet[Vlopse],
        mapping: QuestionMapper,
        sources: dict[str, DSAQuestion],
        targets: dict[str, VLOPSEQuestion],
    ) -> None:
        self.vlopse_qs = vlopse_qs
        self.mapping = mapping
        self.sources = sources
        self.targets = targets

    @property
    @deprecated("Use vlopse qs")
    def vlopse(self) -> list[str]:
        return self.mapping.vlopse

    # @override
    # def __getitem__(self, key: VLOPSEQuestion) -> Sequence[DSAQuestion]:
    #     ...

    # @override
    # def __getitem__(self, key: DSAQuestion) -> VLOPSEQuestion:
    #     ...

    # def __getitem__(self, key):

    #     return self.__dict__[key]

    @deprecated("Stuff from wizard refactoring")
    def source_keys(self) -> dict[str, list[str]]:
        assert len(self.vlopse) == 1, "Behaviour might differ"
        mappings = self.mapping.mapping._vlopse2mappings[self.vlopse[0]]
        return {m.vlopse_id: m.dsa_ids for m in mappings}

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

    def dsa_questions(self) -> list[FormQuestion]:
        return [
            FormQuestion(self.sources[unified.question], unified.required)
            for unified in self.compute_requirement_dependency()
        ]

    @property
    def vlopse(self) -> list[str]:
        return self.mapping.vlopse

    @property
    def texts(self) -> dict[str, str]:
        return {key: q.text for key, q in self.targets.items()}

    def __repr__(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"Questionaire {self.mapping}"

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
