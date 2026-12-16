from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Annotated, Any
from warnings import deprecated

from django.forms import ValidationError
from django.shortcuts import get_object_or_404
from ninja import Field, Path, Query, Router, Schema
from ninja.errors import HttpError

from idat.core.api.schema import ActionOut
from idat.dsa40_form_handler.api.schema import (
    ApplicationFieldOut,
    CreateDSAQuestionSchema,
    CreateVlopseQuestionSchema,
    DSAQuestionOut,
    VlopseQuestionOut,
)
from idat.dsa40_form_handler.models import DSAQuestion, VLOPSEQuestion
from idat.dsa40_form_handler.schema import (
    Answer,
    AppliesIf,
    MappedAnswer,
    MappingError,
    MappingResult,
)
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_wizard.forms import QuestionsForm
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest


vlopse_question_router = Router(tags=["vlopse", "question"])


@vlopse_question_router.get("", response=list[VlopseQuestionOut], auth=None)
def list_vlopse_questions(
    request: HttpRequest,
    vlopse_name: Path[str],
) -> QuerySet[VLOPSEQuestion]:
    return VLOPSEQuestion.objects.filter(vlopse__name=vlopse_name).select_related(
        "vlopse"
    )


@vlopse_question_router.get("/{question_key}", response=VlopseQuestionOut, auth=None)
def get_vlopse_question(
    request: HttpRequest,
    vlopse_name: Path[str],
    question_key: str,
) -> VLOPSEQuestion:
    return get_object_or_404(VLOPSEQuestion, vlopse__name=vlopse_name, key=question_key)


@vlopse_question_router.post("", response=ActionOut, auth=None)
def create_vlopse_question(
    request: HttpRequest,
    vlopse_name: Path[str],
    data: CreateVlopseQuestionSchema,
) -> tuple[int, dict[str, bool]]:
    vlopse = get_object_or_404(Vlopse, name=vlopse_name)
    vlopse_question = VLOPSEQuestion(
        vlopse=vlopse, **data.model_dump(exclude_unset=True)
    )

    try:
        vlopse_question.full_clean()
    except ValidationError as e:
        raise HttpError(422, str(e.message_dict)) from e
    vlopse_question.save()
    return 200, {"success": True}


dsa_question_router = Router(tags=["dsa", "question"])


@dsa_question_router.get("", response=list[DSAQuestionOut], auth=None)
def list_dsa_questions(request: HttpRequest) -> QuerySet[DSAQuestion]:
    return DSAQuestion.objects.all()


@dsa_question_router.get("/{key}", response=DSAQuestionOut, auth=None)
def get_dsa_question(request: HttpRequest, key: str) -> DSAQuestion:
    return get_object_or_404(DSAQuestion, key=key)


@dsa_question_router.post("", response=ActionOut, auth=None)
def create_dsa_question(
    request: HttpRequest, data: CreateDSAQuestionSchema
) -> tuple[int, dict[str, bool]]:
    dsa_question = DSAQuestion(**data.model_dump(exclude_unset=True))

    try:
        dsa_question.full_clean()
    except ValidationError as e:
        raise HttpError(422, str(e.message_dict)) from e
    dsa_question.save()
    return 200, {"success": True}


form_router = Router(tags=["form"])

form_service = FormService()
config_service = ConfigService()


def get_vlopse_or_322(vlopse: list[str]) -> QuerySet[Vlopse]:
    # FIXME: Should remove the 322 return code
    selected_vlopses = Vlopse.objects.filter(name__in=vlopse)
    if len(selected_vlopses) != len(vlopse):
        names = [v.name for v in selected_vlopses]
        missing = [v for v in vlopse if v not in names]
        if missing:
            raise HttpError(322, f"Unknown vlopse(s): {missing}")
    return selected_vlopses


@form_router.get(
    "questions",
    response=list[ApplicationFieldOut],
    auth=None,
)
def applicable_questions(
    request: HttpRequest,
    vlopse: list[str] = Query(...),  # noqa: B008
) -> list[ApplicationFieldOut]:
    vlopse_qs = get_vlopse_or_322(vlopse)
    questionnaire = form_service.build_questionnaire(vlopse_qs)

    response: list[ApplicationFieldOut] = []
    for q, req, _ in questionnaire.form_questions():
        opts = form_service.compute_options(q)
        out = ApplicationFieldOut(
            key=q.key,
            text=q.text,
            options=opts,
            category=q.category,
            input_type=q.input_type,
            required=req,
        )
        response.append(out)

    return response


class MappedAnswerWithText(MappedAnswer):
    text: str


class MappingErrorWithText(MappingError):  # noqa: N818
    text: str


MappingResultWithText = Annotated[
    MappedAnswerWithText | MappingErrorWithText, Field(discriminator="type")
]


class AnswerRequest(Schema):
    answers: dict[str, Any]


class TransformResponse(Schema):
    by_vlopse: dict[str, list[MappingResultWithText]]


class ValidationErrorSchema(Schema):
    message: str
    code: str


class ValidationResponse(Schema):
    errors: dict[str, list[ValidationErrorSchema]]
    ok: bool


@form_router.post("/validate", response=ValidationResponse, auth=None)
def validate_answers(
    request: HttpRequest,
    data: AnswerRequest,
    vlopse: list[str] = Query(...),  # noqa: B008
) -> dict:
    vlopse_qs = get_vlopse_or_322(vlopse)
    questionnaire = form_service.build_questionnaire(vlopse_qs)
    form = QuestionsForm(
        data=data.answers, form_questions=questionnaire.form_questions()
    )
    if not form.is_valid():
        return {"errors": form.errors.get_json_data(), "ok": False}
    return {"errors": {}, "ok": True}


@deprecated("Unify how anwswers are communicated")
def compat_conversion(answers: dict[str, Any]) -> dict[str, Answer]:

    return {key: Answer(question_id=key, value=value) for key, value in answers.items()}


@form_router.post("/transform", response=TransformResponse, auth=None)
def transform_answers(
    request: HttpRequest,
    data: AnswerRequest,
    vlopse: list[str] = Query(...),  # noqa: B008
) -> TransformResponse:
    selected_vlopses = get_vlopse_or_322(vlopse)
    questionnaire = form_service.build_questionnaire(selected_vlopses)
    results = form_service.transform_answers(
        questionnaire, compat_conversion(data.answers)
    )

    def with_text(
        q: VLOPSEQuestion, mapping_result: MappingResult
    ) -> MappingResultWithText:
        if isinstance(mapping_result, MappedAnswer):
            return MappedAnswerWithText(
                question_id=mapping_result.question_id,
                value=mapping_result.value,
                text=q.text,
            )
        if isinstance(mapping_result, MappingError):
            return MappingErrorWithText(
                question_id=mapping_result.question_id,
                errors=mapping_result.errors,
                text=q.text,
            )
        msg = f"Unknown mapping result type: {type(mapping_result)}"
        raise ValueError(msg)

    by_vlopse = {
        vlopse.name: [
            with_text(q, mapping_result)
            for q, mapping_result in result.state().items()
            if mapping_result is not None
        ]
        for vlopse, result in results.items()
    }

    return TransformResponse(by_vlopse=by_vlopse)


@form_router.get("/condition", response=Mapping[str, list[AppliesIf]], auth=None)
def get_conditions(
    request: HttpRequest,
    vlopse: list[str] = Query(...),  # noqa: B008
) -> Mapping[str, list[AppliesIf]]:
    selected_vlopses = get_vlopse_or_322(vlopse)
    return config_service.load_conditions(selected_vlopses)
