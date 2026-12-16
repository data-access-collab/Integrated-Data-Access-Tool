from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import BooleanField, CharField, JSONField, QuerySet, TextField
from pydantic import ValidationError as PydanticValidationError

from idat.dsa40_form_handler.form_field_types import (
    ConstraintConfig,
    ShowWhen,
    config_adapter,
)
from idat.dsa40_form_handler.validation.operator import get_operator_by_identifier
from idat.vlopse.models import Vlopse


class InputType(models.TextChoices):
    TEXT = "text"
    FILE_UPLOAD = "file_upload"
    DATE_SELECT = "date_select"
    SELECTION = "selection"
    MULTI_SELECT = "multi_select"
    ISO_3166_1 = "iso-3166-1"
    AMOUNT = "amount"  # a money amount, optionally with a currency (amounts.py)
    LIST = "list"  # answered in entries (config: form_field_types.ListConfig)
    # FIXME: Somehow handle that this shouldnt be set on VLOPSES
    PLATFORM_SPECIFIC = "vlopse_specific"


class QuestionCategory(models.TextChoices):
    GENERAL = "general", "General"  # Fallback category
    CONTACT = "contact_details", "Contact details"
    COLLABORATION = "collaboration", "Collaboration"
    QUALIFICATIONS = "qualifications", "Qualifications"
    AFFILIATION = "affiliation", "Affiliation"
    FUNDING = "funding_commercial_interests", "Funding"
    RESEARCH_PROJECT = "research_project", "Research project"
    TECHNICAL = "technical", "Technical"
    REQUESTED_DATA = "requested_data", "Requested data"
    EXPERIENCE = "previous_experience", "Previous experience"
    DATA_SECURITY = "data_security", "Data security"
    LEGAL = "legal", "Legal"


class VLOPSEQuestion(models.Model):
    """
    Top Level Configuration object for a
    Very Large Online Platforms and Search Engines (VLOPSE)
    """

    key = CharField(max_length=16, unique=True, db_index=True)
    text = TextField()
    vlopse = models.ForeignKey(Vlopse, on_delete=models.CASCADE)
    required = BooleanField(default=True)
    input_type = CharField(
        max_length=16,
        choices=InputType,
        default=InputType.TEXT,
    )
    details = TextField(blank=True)
    config = JSONField(default=dict, blank=True)
    category = CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "VLOPSE Question"

    def __str__(self) -> str:
        max_length = 50
        truncated_text = (
            self.text[:max_length] + "..." if len(self.text) > max_length else self.text
        )
        return f"{self.vlopse.name} [{self.key}] - {truncated_text}"

    @property
    def parsed_config(self) -> ConstraintConfig | None:
        if self.config is None:
            return None
        c = self.config
        return config_adapter.validate_python(c)


class DSAQuestion(models.Model):
    key = CharField(max_length=256, unique=True, db_index=True)
    text = TextField()
    help_text = TextField(blank=True)
    input_type = CharField(
        max_length=16,
        choices=InputType,
        default=InputType.TEXT,
    )
    config = JSONField(default=dict, blank=True)
    # asked only while other questions have given values: {"question": key,
    # "values": [...]}, or {"all" | "any": [those]} (form_field_types.ShowWhen)
    show_when = JSONField(null=True, blank=True)
    # what platforms receive when show_when hid the question (e.g. "No collaborations
    # are planned"); a platform mapping can override it. Empty: nothing.
    when_hidden = TextField(blank=True, default="")
    category = CharField(
        max_length=32,
        choices=QuestionCategory,
        default=QuestionCategory.GENERAL,
    )

    class Meta:
        verbose_name = "DSA Question"

    def __str__(self) -> str:
        return f"Q[{self.key}]('{self.text}')"

    @property
    def parsed_show_when(self) -> ShowWhen | None:
        return None if self.show_when is None else ShowWhen.from_json(self.show_when)

    @property
    def parsed_config(self) -> ConstraintConfig | None:
        if self.config is None:
            return None
        try:
            return config_adapter.validate_python(self.config)
        except PydanticValidationError:
            # TODO: even though its default dict the type discriminator may be missing
            return None


class VLOPSEMappingConfiguration(models.Model):
    vlopse = models.OneToOneField(
        Vlopse,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="configuration",
    )

    def __str__(self) -> str:
        name = self.vlopse.name
        n_rules = self.mappings.count()
        n_conds = self.conditions.count()
        return f"Config({name}, {n_rules} rule(s), {n_conds} condition(s))"

    mappings: QuerySet[MappingRule]
    conditions: QuerySet[Condition]


class Condition(models.Model):
    configuration = models.ForeignKey(
        VLOPSEMappingConfiguration, on_delete=models.CASCADE, related_name="conditions"
    )
    applies_if = models.JSONField(default=dict, blank=True)
    target = CharField(max_length=256)

    def __str__(self) -> str:
        return "Condition"


class MappingRule(models.Model):
    configuration = models.ForeignKey(
        VLOPSEMappingConfiguration, on_delete=models.CASCADE, related_name="mappings"
    )
    target = CharField(max_length=256)
    operation = models.CharField(max_length=64, default="id")
    args = models.JSONField(default=list, blank=True)
    # what this platform question receives for a source its show_when rule hid:
    # {DSA question key: text}; overrides DSAQuestion.when_hidden
    when_hidden = models.JSONField(default=dict, blank=True)
    # the form asks this question once per entry of its source's list (e.g. one
    # field per collaborator), not once for all entries joined
    per_item = BooleanField(default=False)
    # for a source whose options come from each platform's form (the mapper's
    # options_from "platform", e.g. accmod): this form's own type and options
    input_type = CharField(max_length=16, choices=InputType, blank=True, default="")
    options = models.JSONField(default=list, blank=True)
    # map-options: our option -> the platform's ("*": anything else)
    value_map = models.JSONField(default=dict, blank=True)
    # set-value: the text this question always gets
    value = models.TextField(blank=True, default="")
    # the entry questions this rule takes from a list source (Google G44: the
    # collaborators' names); the wizard requires them in each entry
    item_fields = models.JSONField(default=list, blank=True)
    # the most entries the platform accepts from its list source (Google: 9
    # researchers); the wizard allows the lowest of the selected platforms
    max_items = models.PositiveSmallIntegerField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.operation}({self.args}) -> {self.target}"

    def clean(self) -> None:
        # not keyed by field: the admin's rule form has one JSON field for all of
        # them, and a ModelForm rejects errors for fields it doesn't have
        super().clean()
        errors: list[str] = []
        sources = {a for a in self.args if isinstance(a, str)}
        if not isinstance(self.when_hidden, dict) or not all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in self.when_hidden.items()
        ):
            errors.append('"when_hidden" must map question keys to texts.')
        elif unknown := sorted(set(self.when_hidden) - sources):
            keys = ", ".join(unknown)
            errors.append(f'"when_hidden": not a source of this rule: {keys}')
        if not isinstance(self.options, list) or not all(
            isinstance(o, str) for o in self.options
        ):
            errors.append('"options" must be a list of texts.')
        if not isinstance(self.item_fields, list) or not all(
            isinstance(f, str) for f in self.item_fields
        ):
            errors.append('"item_fields" must be a list of question keys.')
        if not isinstance(self.value_map, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in self.value_map.items()
        ):
            errors.append('"value_map" must map options to texts.')
        else:
            # only operations idat implements, with what they need (value_map,
            # value): a rule that loads also runs
            try:
                get_operator_by_identifier(
                    self.operation,
                    value_map=self.value_map,
                    value=self.value,
                    item_fields=self.item_fields,
                )
            except ValueError as e:
                errors.append(str(e))
        if errors:
            raise ValidationError(errors)
