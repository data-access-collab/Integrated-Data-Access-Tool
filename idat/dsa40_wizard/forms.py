from __future__ import annotations

import itertools
import json
import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, NamedTuple

from django import forms
from django.core.exceptions import ValidationError
from django.forms.utils import RenderableMixin
from django.utils.translation import gettext_lazy as _
from pydantic import ValidationError as PydanticValidationError

from idat.core.forms.fields import AmountField, YesNoField, country_field
from idat.dsa40_form_handler.form_field_types import ShowWhen, Text
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    QuestionCategory,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_wizard.sections import SECTION_META, section_label
from idat.dsa40_wizard.text_limits import apply_text_limits
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.forms.boundfield import BoundWidget

    from idat.dsa40_wizard.help import HelpTips

logger = logging.getLogger(__name__)

# Only enforced in the browser
CLIENT_FILE_MAX_SIZE = 10 * 1024 * 1024  # 10 MB

# file types the client file field knows: extension -> content type; fields
# pick their subset. The browser only checks the extension; the file's content
# must be checked when it is saved.
CLIENT_FILE_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
}
DEFAULT_CLIENT_FILE_TYPES = (".pdf", ".docx")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
config_service = ConfigService()


class PlatformGroup(NamedTuple):
    """One group of the platform picker: a Vlopse.PlatformType and its choices."""

    type: str
    label: str
    choices: list[BoundWidget]  # the field's subwidgets, one checkbox each
    members: str  # platform names, shown while the group is collapsed
    open: bool


# Groups that start expanded even without a selection
OPEN_PLATFORM_TYPES = {
    Vlopse.PlatformType.SOCIAL_MEDIA,
    Vlopse.PlatformType.SEARCH_ENGINE,
}


class VlopseSelectionForm(forms.Form):
    # Only active VLOPSEs with a question mapping: without one, their questions and
    # applications can't be built.
    vlopses = forms.ModelMultipleChoiceField(
        queryset=Vlopse.objects.filter(
            active=True, configuration__isnull=False
        ).order_by("name"),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        error_messages={
            "required": "Please select at least one VLOPSE",
            # a draft chose a VLOPSE that was deactivated or lost its mapping since
            "invalid_choice": _(
                "Some of the platforms you chose are no longer available. "
                "Please choose again."
            ),
        },
    )

    @cached_property
    def platform_groups(self) -> list[PlatformGroup]:
        """The checkboxes grouped by platform type, in Vlopse.PlatformType order; empty
        groups are left out. A group starts open when one of its platforms is selected,
        its type is in OPEN_PLATFORM_TYPES, or it is the only group."""
        by_type = defaultdict(list)
        for choice in self["vlopses"]:
            by_type[choice.data["value"].instance.platform_type].append(choice)
        groups = []
        for value, label in Vlopse.PlatformType.choices:
            if not (choices := by_type.get(value)):
                continue
            groups.append(
                PlatformGroup(
                    type=value,
                    label=label,
                    choices=choices,
                    members=", ".join(c.data["value"].instance.name for c in choices),
                    open=value in OPEN_PLATFORM_TYPES
                    or any(c.data["selected"] for c in choices),
                )
            )
        if len(groups) == 1:
            groups[0] = groups[0]._replace(open=True)
        return groups

    @property
    def platform_count(self) -> int:
        """Number of platforms in the picker."""
        return sum(len(group.choices) for group in self.platform_groups)


class ClientFileWidget(forms.Widget):
    """File input whose file stays in the browser.

    The file input itself has no name and is never submitted. The browser
    validates and encrypts the file, stores it in IndexedDB and submits only
    its metadata ({name, size, type, sha256}) as JSON in a hidden input.
    """

    # In forms, <c-file-upload> renders this widget. template_name is only used
    # for bare {{ field }}. Keep in sync with clientFile in wizard.js
    ui_component = "file"
    template_name = "dsa40_wizard/widgets/client_file.html"

    def __init__(
        self,
        attrs: dict | None = None,
        types: tuple[str, ...] = DEFAULT_CLIENT_FILE_TYPES,
    ) -> None:
        super().__init__(attrs)
        self.types = types

    def use_required_attribute(self, initial: object) -> bool:
        # the file input is empty once a file is stored in the browser
        return False

    def format_value(self, value: object) -> str:
        if not value:
            return ""
        return value if isinstance(value, str) else json.dumps(value)

    def get_context(self, name: str, value: object, attrs: dict | None) -> dict:
        context = super().get_context(name, value, attrs)
        context["widget"].update(
            {
                "max_size": CLIENT_FILE_MAX_SIZE,
                "types": json.dumps(
                    {ext: CLIENT_FILE_TYPES[ext] for ext in self.types}
                ),
                "accept": ",".join(self.types),
            }
        )
        return context


def validate_client_file_metadata(value: object) -> None:
    """Check the shape of the metadata the browser reports for a file.

    The server never sees the file here, so it cannot verify type or size; the
    browser does that, and the file itself is validated when it is saved. This
    only keeps malformed values out of the wizard state.
    """
    if not (
        isinstance(value, dict)
        and value.keys() == {"name", "size", "type", "sha256"}
        and isinstance(value["name"], str)
        and 0 < len(value["name"]) <= 255  # noqa: PLR2004
        and isinstance(value["type"], str)
        and len(value["type"]) <= 255  # noqa: PLR2004
        and isinstance(value["size"], int)
        and value["size"] > 0
        and isinstance(value["sha256"], str)
        and SHA256_RE.fullmatch(value["sha256"])
    ):
        msg = "Please select the file again."
        raise ValidationError(msg, code="invalid")


class ClientFileField(forms.JSONField):
    """Metadata of a file kept in the browser.

    `types` are the accepted extensions (keys of CLIENT_FILE_TYPES); the browser
    checks them before storing the file.
    """

    default_validators = [validate_client_file_metadata]

    def __init__(
        self, *, types: tuple[str, ...] = DEFAULT_CLIENT_FILE_TYPES, **kwargs
    ) -> None:
        if unknown := set(types) - CLIENT_FILE_TYPES.keys():
            msg = f"Unknown client file types: {', '.join(sorted(unknown))}"
            raise ValueError(msg)
        self.types = tuple(types)
        kwargs.setdefault("widget", ClientFileWidget(types=self.types))
        super().__init__(**kwargs)

    def bound_data(self, data: object, initial: object) -> object:
        # bound to already parsed metadata (e.g. stored answers), not JSON text
        return data if isinstance(data, dict) else super().bound_data(data, initial)

    def prepare_value(self, value: object) -> object:
        # keep dicts for the review; the widget serializes them
        return value


def get_question_choices(
    question: DSAQuestion | VLOPSEQuestion,
) -> list[tuple[str, str]]:
    """Get choices from the question's config["options"]."""
    if not isinstance(question.config, dict):
        return []
    return [(option, option) for option in question.config.get("options", [])]


def get_text_config(question: DSAQuestion | VLOPSEQuestion) -> Text | None:
    """The question's text config (limits, placeholder), or None when it has none
    or an invalid one."""
    if not isinstance(question.config, dict) or not question.config:
        return None
    try:
        return Text.model_validate(
            {**question.config, "type": question.config.get("type", "text")}
        )
    except PydanticValidationError:
        return None


def text_field(question: DSAQuestion | VLOPSEQuestion, *, long: bool) -> forms.Field:
    """A text answer, one line or prose (a textarea, <c-textarea>), with the
    question's character limits and placeholder (form_field_types.Text).

    CharField puts maxlength / minlength on the widget; <c-textarea> shows the
    maximum as an "n / max" counter."""
    config = get_text_config(question)
    attrs = {"placeholder": config.placeholder} if config and config.placeholder else {}
    widget = forms.Textarea(attrs) if long else forms.TextInput(attrs)
    return forms.CharField(
        widget=widget,
        max_length=config.max_length if config else None,
        min_length=config.min_length if config else None,
    )


def get_show_when(question: DSAQuestion | VLOPSEQuestion) -> ShowWhen | None:
    """The question's show_when rule (only DSAQuestions have one), if it is valid."""
    rule = getattr(question, "show_when", None)
    if not isinstance(rule, dict):
        return None
    try:
        parsed = ShowWhen.from_json(rule)
    except PydanticValidationError:
        logger.warning("Question %s has an invalid show_when: %s", question.key, rule)
        return None
    return None if question.key in parsed.questions else parsed


def get_question_field(question: DSAQuestion | VLOPSEQuestion) -> forms.Field:  # noqa: C901, PLR0911
    """Get the correct form field for a question's input_type.

    A selection without options could never be answered: it falls back to a text
    field and logs a warning, so the data gets fixed.
    """
    is_selection = question.input_type in (InputType.SELECTION, InputType.MULTI_SELECT)
    if is_selection and not get_question_choices(question):
        logger.warning(
            "Question %s is a %s without options; showing a text field.",
            question.key,
            question.input_type,
        )
        return forms.CharField()

    match question.input_type:
        case InputType.TEXT:
            return text_field(question, long=False)
        case InputType.LONG_TEXT:
            return text_field(question, long=True)
        case InputType.ISO_3166_1:
            return country_field()
        case InputType.FILE_UPLOAD:
            return ClientFileField()
        case InputType.SELECTION:
            choices = get_question_choices(question)
            # Yes / No in any order; the toggle always shows Yes first
            if set(choices) == set(YesNoField.CHOICES):
                return YesNoField()
            return forms.ChoiceField(choices=choices)
        case InputType.MULTI_SELECT:
            return forms.MultipleChoiceField(choices=get_question_choices(question))
        case InputType.DATE_SELECT:
            return forms.DateField()
        case InputType.AMOUNT:
            return AmountField()
        case _:
            return forms.CharField()


@dataclass(eq=False)
class DependentField:
    """A field asked only while its conditions hold (DSAQuestion.show_when). It
    sits right under the question of its first condition when that question is in
    its section (else at its own place) and shows or hides there."""

    field: forms.BoundField
    rule: ShowWhen  # its conditions on fields of the form
    shown: bool  # the conditions hold now: the field shows on load
    required: bool  # required while shown
    when_hidden: str = ""  # what platforms receive while it is hidden

    @property
    def rule_json(self) -> str:
        return self.rule.model_dump_json()


@dataclass(eq=False)
class PlatformField:
    """One platform's answer to a platform-specific question."""

    vlopse: Vlopse
    field: forms.BoundField
    required: bool  # required while the question is shown

    @property
    def name(self) -> str:
        return self.vlopse.name

    @property
    def logo(self) -> str:
        return self.vlopse.logo


@dataclass(eq=False)
class PlatformQuestion(RenderableMixin):
    """A question each platform asks in its own way (InputType.PLATFORM_SPECIFIC):
    one field per selected platform that asks it, shown in tabs.

    It stands in for a BoundField in the templates: `component` and as_field_group()
    render it through templates/forms/field.html.
    """

    question: DSAQuestion
    platforms: list[PlatformField]
    renderer: object  # the form's
    help_tip: str = ""  # help-panel tip id, like IdatBoundField.help_tip

    component = "platform-specific"

    @property
    def label(self) -> str:
        return self.question.text

    @property
    def help_text(self) -> str:
        return self.question.help_text

    @property
    def template_name(self) -> str:
        return self.renderer.field_template_name

    @property
    def active(self) -> int:
        """The index of the tab to open: the first one with errors, else the first."""
        return next((i for i, p in enumerate(self.platforms) if p.field.errors), 0)

    def get_context(self) -> dict:
        return {"field": self}

    def as_field_group(self) -> str:
        return self.render()


@dataclass(eq=False)
class FormSection:
    """The fields of one question category, as one section of the form."""

    category: str
    label: str
    icon: str
    description: str
    fields: list[forms.BoundField]
    # field name -> how a field asked only while its conditions hold shows
    dependents: dict[str, DependentField] = field(default_factory=dict)
    # field name -> the platform-specific question it answers for one platform
    platform_questions: dict[str, PlatformQuestion] = field(default_factory=dict)
    # neighbouring sections, for Back / Next
    previous: FormSection | None = field(default=None, repr=False)
    next: FormSection | None = field(default=None, repr=False)

    @property
    def rows(
        self,
    ) -> list[tuple[forms.BoundField | PlatformQuestion, DependentField | None]]:
        """Each question, with its show_when state if it has one. The fields of a
        platform-specific question are one row, at the place of the first."""
        rows = []
        for f in self.fields:
            group = self.platform_questions.get(f.name)
            if group is None:
                rows.append((f, self.dependents.get(f.name)))
            elif f.name == group.platforms[0].field.name:
                # its fields share the question's show_when rule
                rows.append((group, self.dependents.get(f.name)))
        return rows

    @property
    def asked(self) -> list[forms.BoundField]:
        """The fields asked now: dependent fields only while their conditions hold."""
        return [
            f
            for f in self.fields
            if f.name not in self.dependents or self.dependents[f.name].shown
        ]

    @property
    def review_fields(self) -> list[forms.BoundField]:
        return self.asked

    @property
    def total(self) -> int:
        return len(self.asked)

    @property
    def answered(self) -> int:
        return sum(1 for f in self.asked if not is_unanswered(f.value()))

    @property
    def complete(self) -> bool:
        return self.answered == self.total

    @property
    def has_errors(self) -> bool:
        return any(f.errors for f in self.fields)


def is_unanswered(value: object) -> bool:
    """Whether an answer value counts as not answered: None, blank text, or an
    empty selection or file."""
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list) and value and all(isinstance(e, dict) for e in value):
        # a list question's entries: unanswered while no entry has an answer
        return all(is_unanswered(v) for e in value for v in e.values())
    return value in (None, [], {})


class FormQuestion(NamedTuple):
    """A question for a QuestionsForm, and whether the form requires an answer."""

    question: DSAQuestion | VLOPSEQuestion
    required: bool
    platform_questions: list[VLOPSEQuestion] = []

    @property
    def field_names(self) -> list[str]:
        """The form fields (= keys in the wizard state's answers) it is asked with."""
        if self.platform_questions:
            return [q.key for q in self.platform_questions]
        return [self.question.key]


def add_controlling_questions(form_questions: list[FormQuestion]) -> list[FormQuestion]:
    """Add the questions that form questions depend on (show_when) when no selected
    platform asks them, e.g. collab-binary for collab-list: the researcher still
    says whether the dependent question applies. Each added question comes right
    before the first question that needs it, and is required if a required
    question depends on it. Repeats for questions that depend on added ones.
    """
    result = list(form_questions)
    keys = {fq.question.key for fq in result}
    pending = result
    while pending:
        needed: dict[str, tuple[bool, str]] = {}  # key -> (required, first dependent)
        for fq in pending:
            rule = get_show_when(fq.question)
            for key in rule.questions if rule else []:
                if key in keys:
                    continue
                required, first = needed.get(key, (False, fq.question.key))
                needed[key] = (required or fq.required, first)
        keys |= needed.keys()  # unknown keys too, so the loop ends
        pending = []
        for question in DSAQuestion.objects.filter(pk__in=list(needed)):
            required, first = needed[question.key]
            added = FormQuestion(question, required)
            at = next(i for i, fq in enumerate(result) if fq.question.key == first)
            result.insert(at, added)
            pending.append(added)
    return result


class QuestionsForm(forms.Form):
    def __init__(
        self,
        *args,
        form_questions: list[FormQuestion],
        list_options: dict | None = None,
        text_limits: dict | None = None,
        **kwargs,
    ) -> None:
        """One field per form question; a platform-specific question gets one per
        platform, named after the platform's question. Prefill answers with Django's
        `initial` ({question key: value}); a bound form shows its data instead.

        `list_options` ({list question key: lists.ListOptions}): what the selected
        platforms need from each list question (required entry questions, maximum).
        `text_limits` ({text question key: text_limits.TextLimit}): the most
        characters the selected platforms accept."""
        super().__init__(*args, **kwargs)
        # the question behind each field, by field name (= question key)
        self.questions: dict[str, DSAQuestion | VLOPSEQuestion] = {}
        # field name -> the platform-specific question it answers for one platform
        self.platform_sources: dict[str, DSAQuestion] = {}
        self.list_options = list_options or {}
        self.text_limits = text_limits or {}
        self._entry_questions: dict | None = None
        self._form_questions = form_questions
        for fq in form_questions:
            if not fq.platform_questions:
                self.add_question_field(fq.question, fq.required)
            for question in fq.platform_questions:
                self.add_question_field(question, question.required)
                self.platform_sources[question.key] = fq.question
        self._init_show_when()

    def entry_questions(self) -> dict:
        """The entry questions of the form's list questions, by key (one query)."""
        if self._entry_questions is None:
            from .lists import entry_questions_for  # noqa: PLC0415

            self._entry_questions = entry_questions_for(
                fq.question
                for fq in self._form_questions
                if fq.question.input_type == InputType.LIST
            )
        return self._entry_questions

    def add_question_field(
        self, question: DSAQuestion | VLOPSEQuestion, required: bool
    ) -> None:
        field = None
        if question.input_type == InputType.LIST and isinstance(question, DSAQuestion):
            from .lists import make_list_field  # noqa: PLC0415

            field = make_list_field(
                question,
                self.list_options.get(question.key),
                self.entry_questions(),
            )
        field = field or get_question_field(question)
        field.label = question.text
        field.required = required
        if isinstance(question, DSAQuestion):
            field.help_text = question.help_text
            apply_text_limits(field, self.text_limits.get(question.key))
        self.fields[question.key] = field
        self.questions[question.key] = question

    def source_question(self, name: str) -> DSAQuestion | VLOPSEQuestion:
        return self.platform_sources.get(name, self.questions[name])

    @cached_property
    def platform_questions(self) -> list[PlatformQuestion]:
        """The platform-specific questions, each with one field per platform."""
        grouped: dict[str, PlatformQuestion] = {}
        for name, source in self.platform_sources.items():
            group = grouped.setdefault(
                source.key, PlatformQuestion(source, [], self.renderer)
            )
            group.platforms.append(
                PlatformField(
                    vlopse=self.questions[name].vlopse,
                    field=self[name],
                    required=self.questions[name].required,
                )
            )
        return list(grouped.values())

    def set_help_tips(self, tips: HelpTips) -> None:
        """Mark the fields of questions with tips (help_tip = field name): they get a
        help icon, and the help panel shows their tips while they are active."""
        groups = {g.question.key: g for g in self.platform_questions}
        for question in tips.questions:
            target = groups.get(question.key) or self.fields[question.key]
            target.help_tip = question.key

    def _init_show_when(self) -> None:
        """Collect the show_when rules, with their conditions on questions in the
        form (a condition on a question outside the form does not apply; without
        any, the field always shows)."""
        # field name -> its rule
        self.rules: dict[str, ShowWhen] = {}
        for key in self.questions:
            # Uncertain, if this show when applies to platform specific
            rule = get_show_when(self.source_question(key))
            kept = (
                [c for c in rule.conditions if c.question in self.fields]
                if rule
                else []
            )
            if kept:
                self.rules[key] = ShowWhen(match=rule.match, conditions=kept)
        for key in list(self.rules):
            if self._loops(key):
                logger.warning("show_when of %s loops; ignored", key)
                del self.rules[key]
        self.required_when_shown = {k: self.fields[k].required for k in self.rules}
        # unbound, the browser sets `required` while a field shows
        # (_questions_form.html), so the asterisk shows when it appears
        if self.is_bound:
            for key in self.rules:
                self.fields[key].required = self.required_when_shown[
                    key
                ] and self.is_shown(key)

    def _loops(self, key: str) -> bool:
        """Whether field `key` depends on itself through its conditions."""
        pending, seen = [key], set()
        while pending:
            at = pending.pop()
            for question in self.rules[at].questions if at in self.rules else []:
                if question == key:
                    return True
                if question not in seen:
                    seen.add(question)
                    pending.append(question)
        return False

    def answer_values(self, key: str) -> list[str]:
        """The answer to field `key` as a list of strings: submitted when bound,
        else initial. Yes / No toggles give "Yes" / "No"."""
        field_ = self.fields[key]
        if self.is_bound:
            raw = field_.widget.value_from_datadict(
                self.data, self.files, self.add_prefix(key)
            )
            try:
                value = field_.to_python(raw)
            except ValidationError:
                value = raw
        else:
            value = self.get_initial_for_field(field_, key)
        values = value if isinstance(value, (list, tuple)) else [value]
        return [str(v) for v in values if v not in (None, "")]

    def is_shown(self, key: str) -> bool:
        """Whether field `key` is asked: its conditions hold, all or any of them.
        A condition holds when its field is asked and has one of the values."""
        rule = self.rules.get(key)
        if rule is None:
            return True
        holds = (
            self.is_shown(c.question)
            and bool(set(self.answer_values(c.question)) & set(c.values))
            for c in rule.conditions
        )
        return all(holds) if rule.match == "all" else any(holds)

    def clean(self) -> dict:
        """Clear the answers of fields that are not asked, so a stale answer never
        reaches a platform."""
        cleaned_data = super().clean()
        for key in self.rules:
            if key in cleaned_data and not self.is_shown(key):
                cleaned_data[key] = self.fields[key].to_python(None)
        return cleaned_data

    def _dependents(self) -> dict[str, DependentField]:
        """The show_when state of each field that has a rule, by field name."""
        return {
            key: DependentField(
                field=self[key],
                rule=self._with_field_names(rule),
                shown=self.is_shown(key),
                required=self.required_when_shown[key],
                when_hidden=getattr(self.source_question(key), "when_hidden", ""),
            )
            for key, rule in self.rules.items()
        }

    def _with_dependents_under_their_questions(
        self, section_fields: list[forms.BoundField]
    ) -> list[forms.BoundField]:
        """The fields of one section, each dependent field (one with a show_when
        rule) right under the question it depends on (its rule's first condition),
        after that question's earlier dependents. Dependents of dependents move
        along with them; a dependent whose question is in another section stays
        where it is.
        """
        names = {f.name for f in section_fields}

        def controlling_question(f: forms.BoundField) -> str | None:
            rule = self.rules.get(f.name)
            question = rule.conditions[0].question if rule else None
            return question if question in names else None

        dependents: dict[str, list[forms.BoundField]] = defaultdict(list)
        for f in section_fields:
            if question := controlling_question(f):
                dependents[question].append(f)

        ordered: list[forms.BoundField] = []

        def add(f: forms.BoundField) -> None:
            ordered.append(f)
            for dependent in dependents[f.name]:
                add(dependent)

        for f in section_fields:
            if not controlling_question(f):
                add(f)
        return ordered

    def _with_field_names(self, rule: ShowWhen) -> ShowWhen:
        """The rule naming its questions by their field names (with the form's
        prefix, e.g. an entry of a list), as the browser looks them up."""
        if not self.prefix:
            return rule
        return rule.model_copy(
            update={
                "conditions": [
                    c.model_copy(update={"question": self.add_prefix(c.question)})
                    for c in rule.conditions
                ]
            }
        )

    def not_asked(self) -> dict[str, str]:
        """The fields their show_when rule hides now, each with what platforms
        receive for it instead (DSAQuestion.when_hidden; "" for nothing)."""
        return {
            key: getattr(self.source_question(key), "when_hidden", "") or ""
            for key in self.rules
            if not self.is_shown(key)
        }

    @cached_property
    def sections(self) -> list[FormSection]:
        """The fields grouped by question category, in SECTION_META order.

        Categories without questions are left out. Within a section, fields keep
        the order of form_questions, except that a dependent field moves right under
        the question it depends on (_with_dependents_under_their_questions).

        Applies to DSAQuestions (Enter Details & Review).
        """
        # TODO: Order fields within a section explicitly (e.g. first name before
        #  email). Currently, they just follow form_questions, which follow the
        #  question mapper, so we should consider an `order` field on DSAQuestion
        #  (and VlopseQuestion).
        fields: dict[str, list[forms.BoundField]] = defaultdict(list)
        for bound_field in self:
            category = self.source_question(bound_field.name).category
            if category not in SECTION_META:
                # unknown category: still shown, under "Other"
                category = QuestionCategory.GENERAL
            fields[category].append(bound_field)

        dependents = self._dependents()
        for category, section_fields in fields.items():
            fields[category] = self._with_dependents_under_their_questions(
                section_fields
            )
        platform_questions = {
            p.field.name: group
            for group in self.platform_questions
            for p in group.platforms
        }

        sections = []
        for category in SECTION_META:
            if not fields[category]:
                continue
            meta = SECTION_META[category]
            sections.append(
                FormSection(
                    category=category,
                    label=section_label(category),
                    icon=meta.icon,
                    description=meta.description,
                    fields=fields[category],
                    dependents={
                        f.name: dependents[f.name]
                        for f in fields[category]
                        if f.name in dependents
                    },
                    platform_questions={
                        f.name: platform_questions[f.name]
                        for f in fields[category]
                        if f.name in platform_questions
                    },
                )
            )
        for previous, following in itertools.pairwise(sections):
            previous.next = following
            following.previous = previous
        return sections

    @property
    def initial_section(self) -> str:
        """The section to show first: the first one with errors, else the first."""
        sections = self.sections
        for section in sections:
            if section.has_errors:
                return section.category
        return sections[0].category if sections else ""
