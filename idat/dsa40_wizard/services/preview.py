"""Preview what each VLOPSE's application contains: the stored wizard answers mapped to
the platform's questions. Shown in the generate and submit steps."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pycountry
from django.template.defaultfilters import filesizeformat

from idat.dsa40_form_handler.models import InputType, VLOPSEQuestion
from idat.dsa40_form_handler.schema import Answer as MappingInput
from idat.dsa40_form_handler.schema import MappedAnswer, MappingError
from idat.dsa40_form_handler.validation.config import get_vlopse_configuration_for
from idat.dsa40_form_handler.validation.mapping import hydrate_mapping
from idat.dsa40_form_handler.validation.transform import AnswerTransformer
from idat.dsa40_wizard.forms import is_unanswered
from idat.dsa40_wizard.sections import section_label
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import DSAQuestion
    from idat.dsa40_form_handler.schema import PlatformMapping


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

    "DE" (country) -> "Germany", ["Posts", "Comments"] -> "Posts, Comments",
    file metadata -> its JSON; unanswered (see is_unanswered) -> None.
    """
    if is_unanswered(value):
        return None
    if input_type == InputType.ISO_3166_1:
        # stored as an alpha-2 code (country_field); make-iso expects the name
        country = pycountry.countries.get(alpha_2=value)
        return country.name if country else value
    if isinstance(value, list):  # multi-select
        return ", ".join(value)
    if isinstance(value, dict):  # file metadata: ClientFileField parses it back
        return json.dumps(value)
    return str(value)


def build_mapping_input(
    state_answers: dict[str, Any], input_types: dict[str, str]
) -> list[MappingInput]:
    """The wizard state's DSA answers ({DSA question key: value}) as input for the
    mapping engine (AnswerTransformer), converted per question input type."""
    return [
        MappingInput(
            question_id=key,
            value=to_mapping_input_value(value, input_types.get(key)),
        )
        for key, value in state_answers.items()
    ]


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


def get_source_keys(mappings: dict[str, PlatformMapping]) -> dict[str, list[str]]:
    """The DSA question keys each VLOPSE question's answer is built from."""
    return {
        key: hydrate_mapping(key, definition).dsa_ids
        for key, definition in mappings.items()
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
    vlopse: Vlopse,
    mapping_input: list[MappingInput],
    dsa_questions: dict[str, DSAQuestion],
) -> VlopseApplicationPreview:
    """Map the DSA answers to the VLOPSE's questions.

    Lists every question the VLOPSE maps, answered or not, in the mapping's order.
    `dsa_questions` ({key: DSAQuestion}) names the sources of each answer.
    Assumes that all required questions are answered when this stage is reached.
    """
    # TODO: Update the form_handler site to not read files from disk on every call
    mappings = get_vlopse_configuration_for(vlopse.name).mappings
    source_keys = get_source_keys(mappings)
    values, errors = map_answers(mappings, mapping_input, source_keys)
    questions = get_mapped_questions(vlopse, mappings)

    fields = []
    for question in questions:
        is_file = question.input_type == InputType.FILE_UPLOAD
        value = values.get(question.key, "")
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
