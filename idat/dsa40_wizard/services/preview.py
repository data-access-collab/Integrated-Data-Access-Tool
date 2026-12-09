"""Preview what each VLOPSE's application contains: the stored wizard answers mapped to
the platform's questions. Shown in the generate and submit steps."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from warnings import deprecated

from django.template.defaultfilters import filesizeformat

from idat.dsa40_form_handler.models import InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.schema import MappedAnswer, MappingError
from idat.dsa40_form_handler.services.form_engine import FormService, TransformResult
from idat.dsa40_form_handler.validation.questionaire import Questionaire
from idat.dsa40_form_handler.validation.transform import AnswerTransformer
from idat.dsa40_wizard.forms import is_unanswered
from idat.dsa40_wizard.sections import section_label
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import DSAQuestion
    from idat.dsa40_form_handler.schema import PlatformMapping

form_service = FormService()


@dataclass
class GeneratedField:
    """One question of a VLOPSE application with its generated answer.

    - `value`: the answer as shown and copied.
    - `sources` names the DSA questions the answer is built from, as
      (section label, question text) pairs: several when the mapping combines
      answers.
    - `error` explains why the platform's mapping could not use an answer
      (e.g. an unknown country).
    """

    key: str
    label: str
    value: str
    is_file: bool
    sources: list[tuple[str, str]]
    error: str = ""


@dataclass
class VlopseApplicationPreview:
    """A VLOPSE application preview in the generate and submit steps: one
    GeneratedField per question, in the mapping's order."""

    vlopse: Vlopse
    fields: list[GeneratedField]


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
    state_answers: dict[str, Any], input_types: dict[str, str]
) -> dict[str, MappingInput]:
    """The wizard state's DSA answers ({DSA question key: value}) as input for the
    mapping engine (AnswerTransformer), converted per question input type."""
    return {
        key: MappingInput(
            question_id=key,
            value=to_mapping_input_value(value, {}),
        )
        for key, value in state_answers.items()
    }


def describe_source(key: str, dsa_questions: dict[str, DSAQuestion]) -> tuple[str, str]:
    """(section label, question text) of a DSA question key; ("", key) if the
    mapping names a DSA question that doesn't exist (a config error)."""
    question = dsa_questions.get(key)
    if question is None:
        return "", key
    return str(section_label(question.category)), question.text


def describe_file(value: str) -> str:
    """ "name (size)" for a mapped file answer (the file metadata as JSON)."""
    print(f"DESCRIBING {value=}")
    try:
        meta = json.loads(value)
        return f"{meta['name']} ({filesizeformat(meta['size'])})"
    except ValueError, TypeError, KeyError:
        return value


def get_source_keys(questionaire: Questionaire) -> dict[str, list[str]]:
    """The DSA question keys each VLOPSE question's answer is built from."""
    return questionaire.source_keys()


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


def map_answers(
    mappings: dict[str, PlatformMapping],
    mapping_input: list[MappingInput],
    source_keys: dict[str, list[str]],
) -> tuple[dict[str, str], dict[str, str]]:
    """Run the VLOPSE's mapping over the DSA answers.

    Returns the mapped answers and the error messages, both by VLOPSE question key.
    Operators reject empty input, so a question whose DSA questions are all
    unanswered stays empty instead of becoming an error.
    TODO: Is this still true?
    """
    answered = {i.question_id for i in mapping_input if i.value is not None}
    values: dict[str, str] = {}
    errors: dict[str, str] = {}
    for result in AnswerTransformer(mappings).map(mapping_input):
        key = result.question_id
        if isinstance(result, MappedAnswer):
            values[key] = result.value
            continue
        has_answer = not answered.isdisjoint(source_keys[key])
        if isinstance(result, MappingError) and has_answer:
            errors[key] = "; ".join(e.message for e in result.errors)
    return values, errors


def get_mapped_questions(
    vlopse: Vlopse, mappings: dict[str, PlatformMapping], questionaire: Questionaire
) -> list[VLOPSEQuestion]:
    """The VLOPSE's questions that its mapping fills, in the mapping's order."""
    by_key = questionaire.targets
    return [by_key[key] for key in mappings if key in by_key]


def build_application_preview(
    vlopse: Vlopse,
    mapping_input: dict[str, MappingInput],
    dsa_questions: dict[str, DSAQuestion],
) -> VlopseApplicationPreview:
    """Map the DSA answers to the VLOPSE's questions.

    Lists every question the VLOPSE maps, answered or not, in the mapping's order.
    `dsa_questions` ({key: DSAQuestion}) names the sources of each answer.
    Assumes that all required questions are answered when this stage is reached.
    """
    # # TODO: Let the caller pass the questionaire instead of rebuilding it here
    # TODO: Allow a questionaire to be "cloned" to a specific vlopse
    questionaire = form_service.build_questionaire(Vlopse.objects.filter(pk=vlopse.pk))
    source_keys = get_source_keys(questionaire)
    result = form_service.transform(questionaire, mapping_input)[vlopse]

    values, errors = result.form, result.errors
    print(f"TRANSFORMED{mapping_input=} INTO {result.result}")
    errors = {key: "; ".join(e.message for e in errs) for key, errs in errors.items()}
    questions = questionaire.questions_for(vlopse)

    fields = []
    for question in questions:
        is_file = question.input_type == InputType.FILE_UPLOAD
        value = values.get(question.key, "").value
        print(f"I GENERATED {question.key} for {vlopse} with {value=} {is_file=}")
        fields.append(
            GeneratedField(
                key=question.key,
                label=question.text,
                value=describe_file(value) if is_file and value else value,
                is_file=is_file,
                sources=[
                    describe_source(key, dsa_questions)
                    for key in source_keys[question.key]
                ],
                error=errors.get(question.key, ""),
            )
        )
    return VlopseApplicationPreview(vlopse=vlopse, fields=fields)

    # result = form_service.transform(questionaire, mapping_input)
    # print(f"MY GOD {vlopse=}, {result=}")
    # result = result[vlopse]

    # return convert_transform_result_to_preview(result, vlopse)


def platform_answers(
    state_answers: dict[str, Any],
    overrides: dict[str, dict[str, Any]] | None,
    vlopse_id: int,
) -> dict[str, Any]:
    """The answers one platform gets: the shared answers, with that platform's
    overrides (state["overrides"]) in their place."""
    return {**state_answers, **(overrides or {}).get(str(vlopse_id), {})}


def build_application_previews(
    vlopse_ids: list[int],
    state_answers: dict[str, Any],
    dsa_questions: dict[str, DSAQuestion],
) -> list[VlopseApplicationPreview]:
    """One preview per selected VLOPSE, in state["vlopses"] order;
    unknown ids are skipped. `dsa_questions` ({key: DSAQuestion}) gives each
    answer's input type and names its sources.
    """
    input_types = {key: q.input_type for key, q in dsa_questions.items()}
    mapping_input = build_mapping_input(state_answers, input_types)
    vlopses = Vlopse.objects.in_bulk(vlopse_ids)
    return [
        build_application_preview(vlopses[vlopse_id], mapping_input, dsa_questions)
        for vlopse_id in vlopse_ids
        if vlopse_id in vlopses
    ]
