"""List questions (input type "list", e.g. collab-list, funding-sources): answered in
entries, each asking the list's entry questions (Figma: Form / Item Block).

The answer is a list of entries, {entry question key: value}. In the browser each
entry's fields are named "<list>-<n>-<entry question>" (n: any number, unique per
entry; a hidden "<list>-<n>" marks the entry), so entries can be added and removed
without renumbering; ListWidget collects them in order. Stored answers (the wizard
state) bind the list key itself to the list of entries.

Each entry is an EntryForm, a QuestionsForm of the entry questions with a prefix, so
its fields render with the usual components, and show_when works within the entry
(a follow-up question on another answer of the same entry).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Any

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from pydantic import ValidationError as PydanticValidationError

from idat.dsa40_form_handler.form_field_types import ListConfig
from idat.dsa40_form_handler.models import DSAQuestion, InputType, MappingRule

from .forms import FormQuestion, QuestionsForm, is_unanswered

if TYPE_CHECKING:
    from collections.abc import Iterable

BLANK_PREFIX = "__prefix__"  # the entry template's number, replaced when adding one


def list_config(question: DSAQuestion) -> ListConfig | None:
    """The question's ListConfig, or None when it is not a valid list."""
    if question.input_type != InputType.LIST or not isinstance(question.config, dict):
        return None
    try:
        return ListConfig.model_validate(question.config)
    except PydanticValidationError:
        return None


@dataclass(frozen=True)
class ListOptions:
    """What the selected platforms need from a list question.

    required: the entry questions each entry must answer (the rules' item_fields,
    and entry questions a platform maps directly), of required platform questions.
    max_entries / max_platform: the lowest maximum of the platforms, and which one.
    """

    required: frozenset[str] = frozenset()
    max_entries: int | None = None
    max_platform: str = ""


def fold_entry_questions(form_questions: list[FormQuestion]) -> list[FormQuestion]:
    """Ask entry questions within their list: a platform that maps an entry question
    directly (Google G23: funding-type) gets the list question instead, at the place
    of the first such entry question, required if any of them is."""
    lists = {
        q.key: (q, config)
        for q in DSAQuestion.objects.filter(input_type=InputType.LIST)
        if (config := list_config(q))
    }
    list_of = {key: q for q, config in lists.values() for key in config.keys}
    result: list[FormQuestion] = []
    at: dict[str, int] = {}  # list key -> its index in result
    for fq in form_questions:
        key = fq.question.key
        target = list_of.get(key, fq.question if key in lists else None)
        if target is None:
            result.append(fq)
            continue
        if target.key in at:
            i = at[target.key]
            result[i] = result[i]._replace(required=result[i].required or fq.required)
        else:
            at[target.key] = len(result)
            result.append(FormQuestion(target, fq.required))
    return result


def list_options(
    vlopse_ids: Iterable[int], form_questions: list[FormQuestion]
) -> dict[str, ListOptions]:
    """ListOptions per list question in form_questions, from the mapping rules of the
    selected platforms."""
    configs = {
        fq.question.key: config
        for fq in form_questions
        if (config := list_config(fq.question))
    }
    if not configs:
        return {}
    rules = list(
        MappingRule.objects.filter(
            configuration__vlopse_id__in=list(vlopse_ids)
        ).select_related("configuration__vlopse")
    )
    from idat.dsa40_form_handler.models import VLOPSEQuestion  # noqa: PLC0415

    required_targets = set(
        VLOPSEQuestion.objects.filter(
            key__in={r.target for r in rules}, required=True
        ).values_list("key", flat=True)
    )
    options = {}
    for key, config in configs.items():
        required: set[str] = set()
        limits: list[tuple[int, str]] = []
        for rule in rules:
            args = [a for a in rule.args if isinstance(a, str)]
            direct = set(args) & set(config.keys)
            if key not in args and not direct:
                continue
            if rule.target in required_targets:
                required |= direct | (set(rule.item_fields) & set(config.keys))
            if key in args and rule.max_items:
                limits.append((rule.max_items, rule.configuration.vlopse.name))
        if config.max:
            limits.append((config.max, ""))
        max_entries, max_platform = min(limits) if limits else (None, "")
        options[key] = ListOptions(frozenset(required), max_entries, max_platform)
    return options


@dataclass
class EntryRow:
    """One row of an entry's layout: one full-width field, or half-width fields side
    by side. A field asked only after an answer of the same entry is a row of its own,
    indented under its trigger (follow_up)."""

    fields: list[tuple[forms.BoundField, Any]] = field(default_factory=list)
    follow_up: bool = False


class EntryForm(QuestionsForm):
    """One entry of a list question: its entry questions, prefixed "<list>-<n>"."""

    def __init__(self, *args, config: ListConfig, **kwargs) -> None:
        self.config = config
        self.open = False  # shown open first (ListField.entry_forms)
        super().__init__(*args, **kwargs)
        for key, rule in self.rules.items():
            values = [v for c in rule.conditions for v in c.values]
            reason = _("Asked because you answered “%(values)s” above.") % {
                "values": " / ".join(values)
            }
            help_text = self.fields[key].help_text
            self.fields[key].help_text = f"{reason} {help_text}".strip()

    @cached_property
    def number(self) -> str:
        """The entry's number in its field names ("3" of "collab-list-3")."""
        return self.prefix.rsplit("-", 1)[-1] if self.prefix else ""

    @property
    def rows(self) -> list[EntryRow]:
        widths = {e.key: e.width for e in self.config.entries}
        dependents = self._dependents()
        rows: list[EntryRow] = []
        for bound_field in self:
            dependent = dependents.get(bound_field.name)
            half = widths.get(bound_field.name) == "half" and not dependent
            last = rows[-1] if rows else None
            if (
                half
                and last
                and not last.follow_up
                and len(last.fields) == 1
                and widths.get(last.fields[0][0].name) == "half"
            ):
                last.fields.append((bound_field, dependent))
            else:
                rows.append(EntryRow([(bound_field, dependent)], bool(dependent)))
        return rows

    @property
    def title(self) -> str:
        """The entry's name from its name_from answers ("Ada Lovelace"), or ""."""
        parts = [
            " ".join(self.answer_values(key))
            for key in self.config.name_from
            if key in self.fields
        ]
        return " ".join(p for p in parts if p)

    @property
    def summary(self) -> str:
        """The entry's other answers in one line, for the review: "Uni Example ·
        a@uni.example · Data analyst"."""
        values = [
            str(f.display_value)
            for f in self
            if f.name not in self.config.name_from
            and self.is_shown(f.name)
            and not is_unanswered(f.value())
        ]
        return " · ".join(values)

    @property
    def is_blank(self) -> bool:
        return all(not self.answer_values(key) for key in self.fields)

    def _required_now(self, key: str) -> bool:
        return self.is_shown(key) and self.required_when_shown.get(
            key, self.fields[key].required
        )

    @property
    def required_total(self) -> int:
        return sum(self._required_now(k) for k in self.fields)

    @property
    def required_answered(self) -> int:
        return sum(
            self._required_now(k) and bool(self.answer_values(k)) for k in self.fields
        )

    @property
    def error_count(self) -> int:
        return sum(1 for f in self if f.errors) if self.is_bound else 0

    @property
    def status(self) -> str:
        """error (answers to fix, wins), complete or incomplete."""
        if self.error_count:
            return "error"
        if self.required_answered < self.required_total:
            return "incomplete"
        return "complete"


class ListWidget(forms.Widget):
    """Collects a list question's entries from the submitted fields (see the module
    docstring); rendered by <c-forms.item-block> (templates/forms/field.html)."""

    ui_component = "list"

    def __init__(self, attrs: dict | None = None) -> None:
        super().__init__(attrs)
        self.list_field: ListField | None = None  # set by ListField

    def value_from_datadict(self, data: Any, files: Any, name: str) -> list[dict]:  # noqa: ANN401
        stored = data.get(name)
        if isinstance(stored, list):  # stored answers: the entries themselves
            return stored
        pattern = re.compile(rf"^{re.escape(name)}-(\d+)(?:-|$)")
        numbers = sorted({int(m[1]) for key in data if (m := pattern.match(key))})
        entries = []
        for n in numbers:
            entry = self.list_field.entry_form(prefix=f"{name}-{n}", data=data, files=files)
            entries.append({key: entry[key].data for key in entry.fields})
        return entries

    def value_omitted_from_data(self, data: Any, files: Any, name: str) -> bool:  # noqa: ANN401
        return False


class ListField(forms.Field):
    """A list question's answer: its entries, each cleaned by an EntryForm. Entries
    without any answer are dropped; an entry with answers to fix fails the list."""

    widget = ListWidget

    def __init__(
        self,
        *,
        config: ListConfig,
        entry_questions: list[FormQuestion],
        options: ListOptions | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.config = config
        self.entry_questions = entry_questions
        self.options = options or ListOptions()
        self.widget.list_field = self

    def __deepcopy__(self, memo: dict) -> ListField:
        result = super().__deepcopy__(memo)
        result.widget.list_field = result
        return result

    @property
    def max_entries(self) -> int | None:
        return self.options.max_entries

    def entry_form(self, *, prefix: str, **kwargs) -> EntryForm:
        return EntryForm(
            prefix=prefix,
            config=self.config,
            form_questions=self.entry_questions,
            **kwargs,
        )

    @staticmethod
    def entry_data(entry: dict, prefix: str) -> dict:
        """An entry as form data for an EntryForm with `prefix`."""
        return {f"{prefix}-{key}": value for key, value in entry.items()}

    def to_python(self, value: object) -> list[dict]:
        if not isinstance(value, list):
            return []
        return [e for e in value if isinstance(e, dict)]

    def clean(self, value: object) -> list[dict]:
        entries = [
            e
            for e in self.to_python(value)
            if not all(is_unanswered(v) for v in e.values())
        ]
        noun = self.config.noun
        if self.required and not entries:
            raise ValidationError(
                _("Add at least one %(noun)s.") % {"noun": noun}, code="required"
            )
        if self.config.min and len(entries) < self.config.min:
            raise ValidationError(
                _("Add at least %(min)d entries.") % {"min": self.config.min},
                code="min_entries",
            )
        if self.max_entries is not None and len(entries) > self.max_entries:
            raise ValidationError(
                _("At most %(max)d entries are possible.") % {"max": self.max_entries},
                code="max_entries",
            )
        cleaned, to_fix = [], 0
        for entry in entries:
            form = self.entry_form(prefix="entry", data=self.entry_data(entry, "entry"))
            if form.is_valid():
                cleaned.append(dict(form.cleaned_data))
            else:
                to_fix += 1
        if to_fix:
            raise ValidationError(
                ngettext(
                    "%(count)d entry has answers to fix.",
                    "%(count)d entries have answers to fix.",
                    to_fix,
                )
                % {"count": to_fix},
                code="entries",
            )
        return cleaned

    def entry_forms(self, bound_field: forms.BoundField) -> list[EntryForm]:
        """The entries to show: the submitted ones (bound, with their errors) or the
        stored ones; at least one, empty (the block always shows an entry). The
        first entry with answers to fix is `open`, else a single entry."""
        name = bound_field.html_name
        if bound_field.form.is_bound:
            result = [
                self.entry_form(
                    prefix=f"{name}-{n}", data=self.entry_data(entry, f"{name}-{n}")
                )
                for n, entry in enumerate(bound_field.data or [{}])
            ]
        else:
            result = [
                self.entry_form(prefix=f"{name}-{n}", initial=entry)
                for n, entry in enumerate(bound_field.value() or [{}])
            ]
        to_fix = [entry for entry in result if entry.error_count]
        if to_fix or len(result) == 1:
            (to_fix or result)[0].open = True
        return result

    def blank_form(self, bound_field: forms.BoundField) -> EntryForm:
        """The entry "Add" copies, numbered BLANK_PREFIX."""
        return self.entry_form(prefix=f"{bound_field.html_name}-{BLANK_PREFIX}")


def make_list_field(
    question: DSAQuestion, options: ListOptions | None, entry_questions: dict
) -> forms.Field | None:
    """The ListField of a list question; None when its config is invalid or names no
    entry question that exists."""
    config = list_config(question)
    if config is None:
        return None
    options = options or ListOptions()
    asked = [
        FormQuestion(entry_questions[key], key in options.required)
        for key in config.keys
        if key in entry_questions
    ]
    if not asked:
        return None
    return ListField(config=config, entry_questions=asked, options=options)


def entry_questions_for(questions: Iterable[DSAQuestion]) -> dict[str, DSAQuestion]:
    """The entry questions of the list questions among `questions`, by key."""
    keys = {
        key
        for q in questions
        if (config := list_config(q))
        for key in config.keys
    }
    return {q.key: q for q in DSAQuestion.objects.filter(key__in=keys)} if keys else {}
