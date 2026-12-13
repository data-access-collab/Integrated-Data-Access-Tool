"""Preview what each VLOPSE's application contains: the stored wizard answers mapped to
the platform's questions. Shown in the generate and submit steps."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from warnings import deprecated

from django.template.defaultfilters import filesizeformat

from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.schema import PlatformMapping
from idat.dsa40_form_handler.services.form_engine import FormService, TransformResult
from idat.dsa40_form_handler.validation.mapping import hydrate_mapping
from idat.dsa40_form_handler.validation.transform import AnswerTransformer
from idat.dsa40_wizard.forms import FormQuestion, QuestionsForm, is_unanswered
from idat.dsa40_wizard.sections import section_label
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_form_handler.validation.questionnaire import Questionnaire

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


def entry_question_answers(
    answers: dict[str, Any], not_asked: dict[str, str]
) -> dict[str, list[str] | None]:
    """{entry question key: its answers in all entries} for the list answers
    (entries: one dict per entry), without repeats and empty answers; None when
    no entry answers it."""
    found: dict[str, list[str]] = {}
    for key, value in answers.items():
        if key in not_asked or not isinstance(value, list):
            continue
        for entry in value:
            if not isinstance(entry, dict):
                break
            for entry_key, entry_value in entry.items():
                values = found.setdefault(entry_key, [])
                for v in (
                    entry_value if isinstance(entry_value, list) else [entry_value]
                ):
                    if not is_unanswered(v) and str(v) not in values:
                        values.append(str(v))
    return {k: v or None for k, v in found.items()}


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
    result = {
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
    # a platform question can take an entry question of a list directly (Google
    # G23: funding-type): it gets the answers of all entries
    for key, value in entry_question_answers(answers, not_asked).items():
        result.setdefault(key, MappingInput(question_id=key, value=value))
    return result


def describe_source(key: str, dsa_questions: dict[str, DSAQuestion]) -> tuple[str, str]:
    """(section label, question text) of a DSA question key; ("", key) if the
    mapping names a DSA question that doesn't exist (a config error)."""
    question = dsa_questions.get(key)
    if question is None:
        return "", key
    return str(section_label(question.category)), question.text


def describe_file(value: str) -> str:
    """ "name (size)" for a mapped file answer (the file metadata as JSON)."""
    try:
        meta = json.loads(value)
        return f"{meta['name']} ({filesizeformat(meta['size'])})"
    except ValueError, TypeError, KeyError:
        return value


def get_source_keys(questionaire: Questionaire, vlopse: Vlopse) -> dict[str, list[str]]:
    """The DSA question keys each VLOPSE question's answer is built from."""
    return {
        m.vlopse_id: m.dsa_ids
        for m in questionaire.mapping.mapping._vlopse2mappings[vlopse.name]
    }


def map_answers(
    mappings: dict[str, PlatformMapping],
    mapping_input: list[MappingInput],
    source_keys: dict[str, list[str]],
) -> tuple[dict[str, str], dict[str, str]]:
    """Run the VLOPSE's mapping over the DSA answers.

    Returns the mapped answers and the error messages, both by VLOPSE question key.
    Operators reject empty input, so a question whose DSA questions are all
    unanswered stays empty instead of becoming an error.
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
    vlopse: Vlopse, mappings: dict[str, PlatformMapping]
) -> list[VLOPSEQuestion]:
    """The VLOPSE's questions that its mapping fills, in the mapping's order."""
    questions = VLOPSEQuestion.objects.filter(vlopse=vlopse, key__in=mappings.keys())
    by_key = {q.key: q for q in questions}
    return [by_key[key] for key in mappings if key in by_key]


def build_application_preview(
    result: TransformResult,
    mapping_input: dict[str, MappingInput],
    not_asked: dict[str, str] | None = None,
) -> VlopseApplicationPreview:
    """Map the DSA answers to the VLOPSE's questions.

    Lists every question the VLOPSE maps, answered or not, in the mapping's order.
    `dsa_questions` ({key: DSAQuestion}) names the sources of each answer.
    Assumes that all required questions are answered when this stage is reached.
    """
    # TODO: Update the form_handler site to not read files from disk on every call
    source_keys = get_source_keys(result.questionaire, result.vlopse)
    vlopse = result.vlopse
    errors = result.errors

    fields = []
    for question, value in result.zipped_state():
        is_file = question.input_type == InputType.FILE_UPLOAD
        if value is None:
            continue
        value = value and value.value
        fields.append(
            GeneratedField(
                key=question.key,
                label=question.text,
                value=describe_file(value) if is_file and value else value,
                is_file=is_file,
                sources=[
                    describe_source(key, result.questionaire.sources)
                    for key in source_keys[question.key]
                ],
                error=errors.get(question.key, ""),
            )
        )
    return VlopseApplicationPreview(vlopse=vlopse, fields=fields)


def build_application_previews(
    questionaire: Questionaire,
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
    questionnaire: Questionnaire,
    state_answers: dict[str, Any],
    input_types: dict[str, str],
    not_asked: dict[str, str] | None = None,
) -> list[VlopseApplicationPreview]:
    """One preview per selected VLOPSE, in state["vlopses"] order;
    unknown ids are skipped.
    `not_asked`: see build_mapping_input.
    `dsa_questions` ({key: DSAQuestion}) gives each
    answer's input type and names its sources.
    """
    mapping_input = build_mapping_input(state_answers, {})
    result = form_service.transform_answers(questionnaire, mapping_input)
    return [build_application_preview(res) for res in result.values()]
