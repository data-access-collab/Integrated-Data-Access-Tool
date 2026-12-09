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
from django.utils.translation import gettext as _

from idat.core.forms.fields import YesNoField, country_field
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    QuestionCategory,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_wizard.sections import SECTION_META, section_label
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet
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


def has_mapping(vlopse: Vlopse) -> bool:
    """Whether the VLOPSE's questions can be mapped, i.e. it has a mapping
    configuration in the database. Configurations are loaded from the JSON files
    with `manage.py load_mappings` (in dev also `load_mappings mastodon`, which
    is skipped by default)."""
    return hasattr(vlopse, "configuration")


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
    vlopses = forms.ModelMultipleChoiceField(
        queryset=Vlopse.objects.order_by("name"),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        error_messages={"required": "Please select at least one VLOPSE"},
    )

    def clean_vlopses(self) -> QuerySet[Vlopse]:
        """Reject VLOPSEs without a question mapping: their questions and
        applications can't be built."""
        vlopses = self.cleaned_data["vlopses"]
        if unavailable := sorted(v.name for v in vlopses if not has_mapping(v)):
            raise ValidationError(
                _(
                    "Applications for %(names)s can't be created due to missing "
                    "question configs. Please deselect them."
                ),
                code="unavailable",
                params={"names": ", ".join(unavailable)},
            )
        return vlopses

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


def get_question_field(question: DSAQuestion | VLOPSEQuestion) -> forms.Field:  # noqa: PLR0911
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
            return forms.CharField()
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
        case _:
            return forms.CharField()


@dataclass(eq=False)
class FormSection:
    """The fields of one question category, as one section of the form."""

    category: str
    label: str
    icon: str
    description: str
    fields: list[forms.BoundField]
    # neighbouring sections, for Back / Next
    previous: FormSection | None = field(default=None, repr=False)
    next: FormSection | None = field(default=None, repr=False)

    @property
    def total(self) -> int:
        return len(self.fields)

    @property
    def answered(self) -> int:
        return sum(1 for f in self.fields if not is_unanswered(f.value()))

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
    return value in (None, [], {})


class FormQuestion(NamedTuple):
    """A question for a QuestionsForm, and whether the form requires an answer."""

    question: DSAQuestion | VLOPSEQuestion
    required: bool


class QuestionsForm(forms.Form):
    def __init__(
        self,
        *args,
        form_questions: list[FormQuestion],
        **kwargs,
    ) -> None:
        """One field per form question. Prefill answers with Django's `initial`
        ({question key: value}); a bound form shows its data instead."""
        super().__init__(*args, **kwargs)
        # the question behind each field, by field name (= question key)
        self.questions: dict[str, DSAQuestion | VLOPSEQuestion] = {}
        for question, required in form_questions:
            self.add_question_field(question, required)

    def add_question_field(
        self, question: DSAQuestion | VLOPSEQuestion, required: bool
    ) -> None:
        field = get_question_field(question)
        field.label = question.text
        field.required = required
        if isinstance(question, DSAQuestion):
            field.help_text = question.help_text
        self.fields[question.key] = field
        self.questions[question.key] = question

    def set_help_tips(self, tips: HelpTips) -> None:
        """Mark the fields of questions with tips (help_tip = field name): they get a
        help icon, and the help panel shows their tips while they are active."""
        for question in tips.questions:
            self.fields[question.key].help_tip = question.key

    @cached_property
    def sections(self) -> list[FormSection]:
        """The fields grouped by question category, in SECTION_META order.

        Categories without questions are left out. Within a section, fields keep
        the order of form_questions.

        Applies to DSAQuestions (Enter Details & Review).
        """
        # TODO: Order fields within a section explicitly (e.g. first name before
        #  email). Currently, they just follow form_questions, which follow the
        #  question mapper, so we should consider an `order` field on DSAQuestion
        #  (and VlopseQuestion).
        fields: dict[str, list[forms.BoundField]] = defaultdict(list)
        for bound_field in self:
            category = self.questions[bound_field.name].category
            if category not in SECTION_META:
                # unknown category: still shown, under "Other"
                category = QuestionCategory.GENERAL
            fields[category].append(bound_field)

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


class PlatformOverridesForm(QuestionsForm):
    """Answers that deviate from the shared ones for one platform (review step).

    One optional field per DSA question the platform maps (`form_questions`), named
    with the prefix vlopse-<id>. An empty field means no override: the platform gets
    the shared answer. File questions can't be overridden yet.
    """

    def __init__(
        self,
        *args,
        vlopse: Vlopse,
        form_questions: list[FormQuestion],
        **kwargs,
    ) -> None:
        self.vlopse = vlopse
        kwargs.setdefault("prefix", f"vlopse-{vlopse.pk}")
        super().__init__(
            *args,
            form_questions=[
                FormQuestion(fq.question, required=False)
                for fq in form_questions
                if fq.question.input_type != InputType.FILE_UPLOAD
            ],
            **kwargs,
        )
        for override_field in self.fields.values():
            override_field.label = _("Answer for %(platform)s") % {
                "platform": vlopse.name
            }
            override_field.help_text = _("Leave empty to send your general answer.")

    def overrides(self) -> dict[str, object]:
        """The answered fields of a valid form: {question key: cleaned value}."""
        return {
            key: value
            for key, value in self.cleaned_data.items()
            if not is_unanswered(value)
        }


@dataclass
class PlatformOverride:
    """One platform's override field for a question, as shown in the review."""

    vlopse: Vlopse
    field: forms.BoundField

    @property
    def active(self) -> bool:
        """Whether the override is open: it has a value or errors."""
        return bool(self.field.errors) or not is_unanswered(self.field.value())


@dataclass
class ReviewRow:
    """A shared answer in the review and the platforms' override fields for it."""

    field: forms.BoundField
    overrides: list[PlatformOverride]


@dataclass
class ReviewSection:
    section: FormSection
    rows: list[ReviewRow]


def build_review_sections(
    answers_form: QuestionsForm, override_forms: list[PlatformOverridesForm]
) -> list[ReviewSection]:
    """The answers form's sections, each answer with the override fields of the
    platforms that ask its question."""
    return [
        ReviewSection(
            section=section,
            rows=[
                ReviewRow(
                    field=bound_field,
                    overrides=[
                        PlatformOverride(form.vlopse, form[bound_field.name])
                        for form in override_forms
                        if bound_field.name in form.fields
                    ],
                )
                for bound_field in section.fields
            ],
        )
        for section in answers_form.sections
    ]
