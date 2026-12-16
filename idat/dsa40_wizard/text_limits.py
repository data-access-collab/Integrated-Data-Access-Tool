"""Character limits of text answers from the selected platforms.

A platform question records the most characters it accepts (VLOPSEQuestion.config,
form_field_types.Text max_length, from the mapper's constraints). The MAIN question
it takes its answer from gets the lowest limit of the selected platforms: the
textarea counts down to it ("312 / 1,500") and the helper names the platform.

Only rules that pass one MAIN question through count: a rule joining several
answers into one platform field (Google G18) limits their sum, which no single
field can show.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.core.validators import MaxLengthValidator
from django.forms import CharField
from django.utils.formats import number_format
from django.utils.translation import gettext as _

from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEQuestion,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from django import forms

    from .forms import FormQuestion

TEXT_TYPES = (InputType.TEXT, InputType.LONG_TEXT)


@dataclass(frozen=True)
class TextLimit:
    """The lowest maximum of the selected platforms, and which platform sets it."""

    max_length: int
    platform: str


def text_limits(
    vlopse_ids: Iterable[int], form_questions: Iterable[FormQuestion]
) -> dict[str, TextLimit]:
    """{MAIN question key: TextLimit} for the text questions of the form that a
    selected platform limits."""
    keys = {
        fq.question.key
        for fq in form_questions
        if isinstance(fq.question, DSAQuestion) and fq.question.input_type in TEXT_TYPES
    }
    if not keys:
        return {}
    rules = [
        rule
        for rule in MappingRule.objects.filter(
            configuration__vlopse_id__in=list(vlopse_ids)
        ).select_related("configuration__vlopse")
        if not rule.per_item
        and len(rule.args) == 1
        and isinstance(rule.args[0], str)
        and rule.args[0] in keys
    ]
    maxima = {
        q.key: q.config["max_length"]
        for q in VLOPSEQuestion.objects.filter(key__in={r.target for r in rules})
        if isinstance(q.config, dict) and isinstance(q.config.get("max_length"), int)
    }
    limits: dict[str, TextLimit] = {}
    for rule in rules:
        if (maximum := maxima.get(rule.target)) is None:
            continue
        [key] = rule.args
        limit = TextLimit(maximum, rule.configuration.vlopse.name)
        if key not in limits or limit.max_length < limits[key].max_length:
            limits[key] = limit
    return limits


def apply_text_limits(field: forms.Field, limit: TextLimit | None) -> None:
    """Orientation for a text answer: lower the field's maximum to the platform's
    and name it, and state the minimum, in the help text. The maximum itself shows
    as the textarea's counter."""
    if not isinstance(field, CharField):
        return
    notes = []
    if field.min_length:
        notes.append(
            _("At least %(count)s characters.")
            % {"count": number_format(field.min_length, force_grouping=True)}
        )
    if limit and (not field.max_length or limit.max_length < field.max_length):
        field.max_length = limit.max_length
        field.validators.append(MaxLengthValidator(limit.max_length))
        field.widget.attrs["maxlength"] = str(limit.max_length)
        notes.append(
            _("%(platform)s accepts at most %(count)s characters.")
            % {
                "platform": limit.platform,
                "count": number_format(limit.max_length, force_grouping=True),
            }
        )
    if notes:
        field.help_text = " ".join([str(field.help_text), *notes]).strip()
