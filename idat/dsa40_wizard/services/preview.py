"""Preview what each VLOPSE's application contains: the stored wizard answers mapped to
the platform's questions. Shown in the generate step."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from warnings import deprecated

from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.services.form_engine import FormService, TransformResult
from idat.dsa40_wizard.forms import FormQuestion, QuestionsForm, is_unanswered
from idat.vlopse.models import Vlopse

form_service = FormService()


@dataclass
class VlopseApplicationPreview:
    """A VLOPSE application preview in the generate step: its answers in a
    read-only form.

    `mapping_errors` maps question text to message for answers the platform's
    mapping could not use (e.g. an unknown country). Unanswered questions are not
    errors: they show as empty in the form.
    """

    vlopse_name: str
    form: QuestionsForm
    mapping_errors: dict[str, str] = field(default_factory=dict)


def to_mapping_input_value(value: Any, input_type: str | None) -> str | None:  # noqa: ANN401
    """Convert one stored wizard answer into a mapping operator input string
    accepted by AnswerTransformer.map.

    File metadata -> its JSON; unanswered (see is_unanswered) -> None; anything
    else unchanged.
    """
    if is_unanswered(value):
        return None
    if isinstance(value, dict):  # file metadata: ClientFileField parses it back
        return json.dumps(value)
    return value


@deprecated("Pretty useless, maps all unanswered to None using to_mapping_input_value")
def build_mapping_input(
    state_answers: dict[str, Any],
    input_types: dict[str, str],
    not_asked: dict[str, str] | None = None,
) -> dict[str, MappingInput]:
    """The wizard state's DSA answers ({DSA question key: value}) as input for the
    mapping engine (AnswerTransformer), by question key, converted per question
    input type.

    `not_asked` ({key: when_hidden}, QuestionsForm.not_asked) marks the questions
    their show_when rule hid: the mapping fills in when_hidden (or a platform's
    override) for them; "" means nothing.
    """
    not_asked = not_asked or {}
    answers = {**dict.fromkeys(not_asked), **state_answers}
    return {
        key: MappingInput(
            question_id=key,
            value=None
            if key in not_asked
            else to_mapping_input_value(value, input_types.get(key)),
            hidden=key in not_asked,
            when_hidden=not_asked.get(key) or None,
        )
        for key, value in answers.items()
    }


def build_application_preview(
    vlopse: Vlopse, mapping_input: dict[str, Any]
) -> VlopseApplicationPreview:
    """Map the DSAQuestion answers to the VLOPSEQuestions and bind them to a
    read-only form.

    Lists every question the VLOPSE maps, answered or not.
    Assumes that all required questions are answered when this stage is reached.
    """
    # TODO: Let the caller pass the questionaire instead of rebuilding it here
    questionaire = form_service.build_questionaire(Vlopse.objects.filter(pk=vlopse.pk))

    result = form_service.transform(questionaire, mapping_input)[vlopse]

    return convert_transform_result_to_preview(result, vlopse)


def convert_transform_result_to_preview(
    result: TransformResult, vlopse: Vlopse
) -> VlopseApplicationPreview:
    questionaire = result.questionaire
    texts = questionaire.texts
    errors = result.errors

    answered = {
        key: mapped.value
        for key, mapped in result.form.items()
        if not is_unanswered(mapped.value)
    }
    return VlopseApplicationPreview(
        vlopse_name=vlopse.name,
        form=QuestionsForm(
            data=answered,
            form_questions=[
                FormQuestion(q, q.required) for (q, _) in result.result_form()
            ],
        ),
        mapping_errors={
            texts.get(key, key): "; ".join(e.message for e in errs)
            for key, errs in errors.items()
        },
    )


def build_application_previews_new(
    vlopse_ids: list[int],
    state_answers: dict[str, Any],
) -> list[VlopseApplicationPreview]:
    """One preview per selected VLOPSE, in state["vlopses"] order;
    unknown ids are skipped.
    """

    questionaire = form_service.build_questionaire(
        Vlopse.objects.filter(pk__in=vlopse_ids)
    )
    mapping_input = build_mapping_input(state_answers, {})
    # TODO: transform handles list anyhow so we don't need seperation
    results = form_service.transform(questionaire, mapping_input)
    # TODO: turn this into a dict once we want tabbed previews
    return [
        convert_transform_result_to_preview(result, vlopse)
        for vlopse, result in results.items()
    ]


def build_application_previews(
    vlopse_ids: list[int],
    state_answers: dict[str, Any],
    input_types: dict[str, str],
    not_asked: dict[str, str] | None = None,
) -> list[VlopseApplicationPreview]:
    """One preview per selected VLOPSE, in state["vlopses"] order;
    unknown ids are skipped. `not_asked`: see build_mapping_input.
    """
    mapping_input = build_mapping_input(state_answers, input_types, not_asked)
    vlopses = Vlopse.objects.in_bulk(vlopse_ids)
    return [
        build_application_preview(vlopses[vlopse_id], mapping_input)
        for vlopse_id in vlopse_ids
        if vlopse_id in vlopses
    ]
