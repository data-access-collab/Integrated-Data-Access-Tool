from typing import Any, override

from django.core.exceptions import NON_FIELD_ERRORS
from django.db import transaction
from django.forms import JSONField, ModelForm, ValidationError

from idat.dsa40_form_handler.models import (
        Condition,
        MappingRule,
        VLOPSEMappingConfiguration
)

RULE_FORMAT = (
    '{"tgt": "src", "tgt2": {"operation": "...", "src": "..." | [...], '
    '"when_hidden": {"src": "..."}, "per_item": true, "input_type": "...", '
    '"options": [...], "value_map": {"ours": "theirs"}, "value": "...", "item_fields": [...]}}'
)
CONDITION_FORMAT = (
    '{"field": [{"question_id": "...", "operator": "...", "value": ...}, ...]}'
)
CONDITION_KEYS = {"question_id", "operator", "value"}
# keys of a rule's long form beside operation and src, as written by the mapper's
# export (mappings/tools/export_idat.py), with their MappingRule defaults
RULE_EXTRAS: dict[str, Any] = {
    "when_hidden": {},
    "per_item": False,
    "input_type": "",
    "options": [],
    "value_map": {},
    "value": "",
    "item_fields": [],
    "max_items": None,
}
RULE_EXTRA_TYPES: dict[str, type] = {
    "when_hidden": dict,
    "per_item": bool,
    "input_type": str,
    "options": list,
    "value_map": dict,
    "value": str,
    "item_fields": list,
    "max_items": (int, type(None)),
}
RULE_EXTRA_TYPE_NAMES = {"max_items": "number"}


def parse_rule(spec: object) -> tuple[str, list[Any]]:
    """Return (operation, src) for one rule value, short or long form."""
    if isinstance(spec, str):
        # Short form: "X2": "email-inst"
        return {"operation": "id", "args": [spec], **RULE_EXTRAS}
        msg = "Rule must be a string or an object."
        raise ValidationError(msg)

    # Long form: "X1": {"operation": "join-space", "src": [...] | "...", ...}
    unknown = set(spec) - {"operation", "src", *RULE_EXTRAS}
    if unknown:
        msg = f"Unknown keys: {', '.join(sorted(unknown))}"
        raise ValidationError(msg)
    operation = spec.get("operation", "id")
    src = spec.get("src", [])
    if not isinstance(operation, str):
        msg = '"operation" must be a string.'
        raise ValidationError(msg)
    if isinstance(src, str):
        src = [src]
    if not isinstance(src, list):
        msg = '"src" must be a string or a list.'
        raise ValidationError(msg)


def serialize_rule(rule: MappingRule) -> dict[str, Any]:
    args = rule.args
    if rule.operation == "id" and len(args) == 1 and isinstance(args[0], str):
        return {rule.target: args[0]}
    src = args[0] if len(args) == 1 and isinstance(args[0], str) else args
    return {rule.target: {"operation": rule.operation, "src": src}}


def parse_condition_list(checks: object) -> list[dict[str, Any]]:
    fields = {"operation": operation, "args": src}
    for key, default in RULE_EXTRAS.items():
        value = spec.get(key, default)
        if not isinstance(value, RULE_EXTRA_TYPES[key]):
            name = RULE_EXTRA_TYPE_NAMES.get(key) or RULE_EXTRA_TYPES[key].__name__
            msg = f'"{key}" must be a {name}.'
            raise ValidationError(msg)
        fields[key] = value
    return fields


def serialize_rule(rule: MappingRule) -> dict[str, Any]:
    """The rule as parse_rule reads it: the short form when it is a plain
    pass-through of one source, else the long form with the extras that are set."""
    args = rule.args
    extras = {
        key: getattr(rule, key)
        for key, default in RULE_EXTRAS.items()
        if getattr(rule, key) != default
    }
    if (
        rule.operation == "id"
        and len(args) == 1
        and isinstance(args[0], str)
        and not extras
    ):
        return {rule.target: args[0]}
    src = args[0] if len(args) == 1 and isinstance(args[0], str) else args
    return {rule.target: {"operation": rule.operation, "src": src, **extras}}


def error_messages(e: ValidationError) -> list[str]:
    """The messages of a model's ValidationError, each with its field if it has one
    ("input_type: Value 'x' is not a valid choice.")."""
    if not hasattr(e, "error_dict"):
        return e.messages
    return [
        m if field == NON_FIELD_ERRORS else f"{field}: {m}"
        for field, messages in e.message_dict.items()
        for m in messages
    ]


def parse_condition_list(checks: Any) -> list[dict[str, Any]]:
    if not isinstance(checks, list):
        msg = "Expected a list of checks."
        raise ValidationError(msg)
    for j, check in enumerate(checks):
        if not isinstance(check, dict) or set(check) != CONDITION_KEYS:
            msg = f"Check {j} must have exactly the keys {', '.join(CONDITION_KEYS)}."
            raise ValidationError(msg)
    return checks


class ConfigForm(ModelForm):
    """_Form_ to create `VLOPSEMappingConfiguration` objects that specify how
    the VLOPSE's application form can be answered using DSA Questions
    Meant for use as a deserializer to read the json based config files
    """

    mappings = JSONField(required=False, help_text=f"Rules: {RULE_FORMAT}")
    conditions = JSONField(required=False, help_text=f"Conditions: {CONDITION_FORMAT}")

    class Meta:
        model = VLOPSEMappingConfiguration
        fields = ["vlopse"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["mappings"] = {
                k: v
                for rule in self.instance.mappings.all()
                for k, v in serialize_rule(rule).items()
            }
            self.initial["conditions"] = {
                c.target: c.applies_if for c in self.instance.conditions.all()
            }

    def _get_object(self, name: str) -> dict[str, Any]:
        if name not in self.data:
            raise ValidationError(
                self.fields[name].error_messages["required"], code="required"
            )
        value = self.cleaned_data[name] or {}
        if not isinstance(value, dict):
            msg = "Expected an object."
            raise ValidationError(msg)
        return value

    def clean_mappings(self) -> list[MappingRule]:
        rules: list[MappingRule] = []
        errors: list[ValidationError] = []
        for target, spec in self._get_object("mappings").items():
            try:
                operation, src = parse_rule(spec)
                rule = MappingRule(target=target, operation=operation, args=src)
                rule.full_clean(exclude=["configuration"])
            except ValidationError as e:
                errors.extend(ValidationError(f"{target}: {m}") for m in e.messages)
            else:
                rules.append(rule)
        if errors:
            raise ValidationError(errors)
        return rules

    def clean_conditions(self) -> list[Condition]:
        conditions: list[Condition] = []
        errors: list[ValidationError] = []
        for target, checks in self._get_object("conditions").items():
            try:
                cond = Condition(target=target, applies_if=parse_condition_list(checks))
                cond.full_clean(exclude=["configuration"])
            except ValidationError as e:
                errors.extend(ValidationError(f"{target}: {m}") for m in e.messages)
            else:
                conditions.append(cond)
        if errors:
            raise ValidationError(errors)
        return conditions

    @override
    def save(self, commit: bool = True) -> VLOPSEMappingConfiguration:
        """Save the configuration to the database. This will _replace_ the current
        mapping configuration for the VLOPSE."""
        if not commit:
            instance = super().save(commit=False)
            parent_save_m2m = self.save_m2m

            def save_m2m() -> None:
                parent_save_m2m()
                self._save_children()

            self.save_m2m = save_m2m
            return instance

        with transaction.atomic():
            instance = super().save(commit=True)
            self._save_children()
        return instance

    def _save_children(self) -> None:
        self.instance.mappings.all().delete()
        self.instance.conditions.all().delete()
        rules = self.cleaned_data["mappings"]
        conditions = self.cleaned_data["conditions"]
        for obj in (*rules, *conditions):
            obj.configuration = self.instance
        MappingRule.objects.bulk_create(rules)
        Condition.objects.bulk_create(conditions)


class MappingRuleForm(ModelForm):
    """_Form_ to create `MappingRule` objects. Meant for use as a deserializer
    to read json based config files for different VLOPSE
    """

    rule = JSONField(
        help_text='{"tgt": "src"} or {"tgt": {"operation": "...", "src": ..., '
        '"when_hidden": {...}, "per_item": ..., "input_type": "...", "options": [...]}}'
    )

    class Meta:
        model = MappingRule
        fields = ["configuration"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["rule"] = serialize_rule(self.instance)

    def clean_rule(self) -> tuple[str, dict[str, Any]]:
        data = self.cleaned_data["rule"]
        if not isinstance(data, dict) or len(data) != 1:
            msg = "Rule must be an object with exactly one key."
            raise ValidationError(msg)
        ((target, spec),) = data.items()
        return target, parse_rule(spec)

    def clean(self) -> dict[str, Any]:
        super().clean()
        if "rule" in self.cleaned_data:
            target, fields = self.cleaned_data["rule"]
            self.instance.target = target
            for name, value in fields.items():
                setattr(self.instance, name, value)
            # the rule's fields aren't form fields, so the ModelForm doesn't
            # check them (e.g. input_type's choices): report them on "rule"
            try:
                self.instance.clean_fields(exclude=["configuration"])
            except ValidationError as e:
                self.add_error("rule", error_messages(e))
        return self.cleaned_data


class ConditionForm(ModelForm):
    """_Form_ to create `Condition` objects. Meant for use as a deserializer
    to read json based config files for different VLOPSE
    """

    condition = JSONField(help_text=f"{CONDITION_FORMAT}")

    class Meta:
        model = Condition
        fields = ["configuration"]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["condition"] = {self.instance.target: self.instance.applies_if}

    def clean_condition(self) -> tuple[str, list[dict[str, Any]]]:
        data = self.cleaned_data["condition"]
        if not isinstance(data, dict) or len(data) != 1:
            msg = "Condition must be an object with exactly one key."
            raise ValidationError(msg)
        ((target, checks),) = data.items()
        return target, parse_condition_list(checks)

    def clean(self) -> dict[str, Any]:
        super().clean()
        if "condition" in self.cleaned_data:
            target, checks = self.cleaned_data["condition"]
            self.instance.target = target
            self.instance.applies_if = checks
        return self.cleaned_data
