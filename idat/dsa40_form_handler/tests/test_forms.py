from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.test import TestCase
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.forms import ConditionForm, ConfigForm, MappingRuleForm
from idat.dsa40_form_handler.models import VLOPSEMappingConfiguration
from idat.vlopse.tests.factories import VlopseFactory

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import Condition, MappingRule


class TestConditionCreateForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()
        cls.config = VLOPSEMappingConfiguration.objects.create(vlopse_id=cls.vlopse.pk)

    CHECKS = [{"question_id": "test1", "operator": "eq", "value": "rofl"}]

    def condition(self):
        return {
            "condition": {"dsa1": self.CHECKS},
            "configuration": self.config.pk,
        }

    def test_applies_if_gets_saved(self):
        form = ConditionForm(self.condition())

        assert form.is_valid(), form.errors
        condition: Condition = form.save()
        assert condition.applies_if == self.CHECKS

    def test_target_and_configuration_are_saved(self):
        form = ConditionForm(self.condition())

        assert form.is_valid(), form.errors
        condition: Condition = form.save()
        assert condition.configuration == self.config
        assert condition.target == "dsa1"

    @pytest.mark.skip(reason="Not implemented yet")
    def test_non_existant_vlopse_question_raises(self):
        data = self.condition()
        data["condition"] = {
            "dsa1": [
                {"question_id": "doesntexist", "operator": "eq", "value": "some_value"}
            ]
        }

        assert not ConditionForm(data).is_valid()

    @pytest.mark.skip(reason="Not implemented yet")
    def test_non_existant_dsa_question_raises(self):
        data = self.condition()
        data["condition"] = {
            "doesntexist": [
                {"question_id": "test1", "operator": "eq", "value": "some_value"}
            ]
        }

        assert not ConditionForm(data).is_valid()

    def test_checks_need_all_keys(self):
        data = self.condition()
        data["condition"] = {"dsa1": [{"question_id": "test1"}]}

        assert not ConditionForm(data).is_valid()

    def test_vlopse_configuration_has_to_exist(self):
        data = self.condition()
        data["configuration"] = "unknown-configuration"
        form = ConditionForm(data)

        assert not form.is_valid()
        assert len(form.errors) == 1
        assert form.errors["configuration"][0] == _(
            "Select a valid choice. That choice is not one of the available choices."
        )


MASTODON = {
    "mappings": {
        "X1": {"src": ["first-name", "last-name"], "operation": "join-space"},
        "X2": "email-inst",
        "X3": {"src": "org-addr-country", "operation": "make-iso"},
        "X4": "data-acc-start",
        "X5": "data-acc-end",
        "X6": "cv",
        "X7": "prev-experience",
    },
    "conditions": {
        "data-acc-end": [
            {
                "question_id": "data-acc-start",
                "operator": "eq",
                "value": "01-07-1992",
            }
        ]
    },
}


class TestConfigurationCreationForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()

    def test_empty_mappings_and_conditions_passes(self):

        form = ConfigForm({"vlopse": self.vlopse.pk, "mappings": [], "conditions": []})

        assert form.is_valid(), form.errors.as_text()

    def test_mappings_are_required(self):
        form = ConfigForm({"vlopse": self.vlopse.pk, "conditions": []})

        assert not form.is_valid(), form.errors.as_text()
        assert len(form.errors) == 1
        assert "mappings" in form.errors
        assert form.errors["mappings"][0] == _("This field is required.")

    def test_conditions_are_required(self):
        form = ConfigForm({"vlopse": self.vlopse.pk, "mappings": []})

        assert not form.is_valid(), form.errors.as_text()
        assert len(form.errors) == 1
        assert "conditions" in form.errors
        assert form.errors["conditions"][0] == _("This field is required.")

    def test_parse_simple_mapping(self):
        form = ConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {"test1": "test2"},
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 1

    def test_parse_complex_mapping(self):
        form = ConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {"test1": {"src": [], "operation": "join-space"}},
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 1

    def test_parse_multiple_mappings(self):
        # TODO
        form = ConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {
                    "test1": {"src": [], "operation": "join-space"},
                    "test2": {"src": [], "operation": "join-comma"},
                },
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 2

    def test_parse_condition(self):
        form = ConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {},
                "conditions": {
                    "test1": [
                        {"question_id": "foo", "operator": "some", "value": "something"}
                    ]
                },
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.conditions.count() == 1

    def test_parsing_mastodon(self):
        form = ConfigForm({"vlopse": self.vlopse.pk, **MASTODON})
        assert form.is_valid(), form.errors.as_text()
        model = form.save()
        assert model.mappings.count() == 7
        assert model.conditions.count() == 1
        assert ConfigForm(instance=model).initial["mappings"] == MASTODON["mappings"]
        assert (
            ConfigForm(instance=model).initial["conditions"] == MASTODON["conditions"]
        )


class TestMappingCreationForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()
        cls.config = VLOPSEMappingConfiguration.objects.create(vlopse_id=cls.vlopse.pk)

    def simple_mapping(self):
        return {"rule": {"test1": "test2"}, "configuration": self.config.pk}

    def complex_mapping(self):
        return {
            "rule": {"test1": {"src": ["foo", "bar"], "operation": "join-space"}},
            "configuration": self.config.pk,
        }

    def test_simplified_mapping_is_valid(self):
        form = MappingRuleForm(self.simple_mapping())
        before = self.config.mappings.count()

        assert form.is_valid(), form.errors
        model: MappingRule = form.save()
        assert model.configuration.mappings.count() == before + 1

    def test_complex_mapping_is_valid(self):
        form = MappingRuleForm(self.complex_mapping())

        assert form.is_valid(), form.errors

    def test_configuration_has_to_exist(self):
        mapping = self.complex_mapping()
        mapping["configuration"] = "unknown"
        form = MappingRuleForm(mapping)

        assert not form.is_valid()
        assert len(form.errors) == 1
        assert "configuration" in form.errors
        assert form.errors["configuration"][0] == _(
            "Select a valid choice. That choice is not one of the available choices."
        )

    def test_rule_with_extras_is_valid(self):
        form = MappingRuleForm(
            {
                "rule": {"test1": {"src": "foo", "when_hidden": {"foo": "none"}}},
                "configuration": self.config.pk,
            }
        )

        assert form.is_valid(), form.errors
        model: MappingRule = form.save()
        assert model.when_hidden == {"foo": "none"}

    def test_invalid_extras_are_reported_on_the_rule(self):
        form = MappingRuleForm(
            {
                "rule": {"test1": {"src": "foo", "input_type": "dropdown"}},
                "configuration": self.config.pk,
            }
        )

        assert not form.is_valid()
        assert list(form.errors) == ["rule"]


# the extra keys the mapper's export writes on a rule (mappings/tools/export_idat.py)
WITH_EXTRAS = {
    "mappings": {
        "X1": {"src": "collab-list", "when_hidden": {"collab-list": "None planned"}},
        "X2": {"src": "collab-list", "per_item": True},
        "X3": {
            "src": "accmod",
            "input_type": "selection",
            "options": ["Web tool", "API"],
        },
        "X4": "email-inst",
    },
    "conditions": {},
}


# TODO(beta) below
@pytest.mark.skip("fix related manager")
class TestRuleExtras(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()

    def save(self, raw: dict) -> VLOPSEMappingConfiguration:
        form = ConfigForm({"vlopse": self.vlopse.pk, **raw})
        assert form.is_valid(), form.errors.as_text()
        return form.save()

    def errors(self, rule: dict) -> list[str]:
        form = ConfigForm(
            {"vlopse": self.vlopse.pk, "mappings": {"X1": rule}, "conditions": {}}
        )
        assert not form.is_valid()
        return form.errors["mappings"]

    def test_extras_are_stored(self):
        config = self.save(WITH_EXTRAS)
        rules = {r.target: r for r in config.mappings}

        assert rules["X1"].when_hidden == {"collab-list": "None planned"}
        assert rules["X2"].per_item is True
        assert rules["X3"].input_type == "selection"
        assert rules["X3"].options == ["Web tool", "API"]
        assert rules["X4"].when_hidden == {}
        assert rules["X4"].per_item is False

    def test_extras_round_trip_through_the_admin_form(self):
        config = self.save(WITH_EXTRAS)

        assert ConfigForm(instance=config).initial["mappings"] == {
            "X1": {
                "operation": "id",
                "src": "collab-list",
                "when_hidden": {"collab-list": "None planned"},
            },
            "X2": {"operation": "id", "src": "collab-list", "per_item": True},
            "X3": {
                "operation": "id",
                "src": "accmod",
                "input_type": "selection",
                "options": ["Web tool", "API"],
            },
            "X4": "email-inst",
        }

    def test_transformations_get_the_rules_when_hidden(self):
        config = self.save(WITH_EXTRAS)
        by_target = {
            t.vlopse_id: t for t in ConfigService().load_transformations(config)
        }

        assert by_target["X1"].when_hidden == {"collab-list": "None planned"}
        assert by_target["X4"].when_hidden == {}

    def test_value_map_and_value_are_stored(self):
        config = self.save(
            {
                "mappings": {
                    "X1": {
                        "src": "org-type",
                        "operation": "map-options",
                        "value_map": {"Nonprofit /NGO": "NGO", "*": "Other"},
                    },
                    "X2": {"src": [], "operation": "set-value", "value": "New"},
                },
                "conditions": {},
            }
        )
        rules = {r.target: r for r in config.mappings}

        assert rules["X1"].value_map == {"Nonprofit /NGO": "NGO", "*": "Other"}
        assert rules["X2"].value == "New"

    def test_unknown_operation_is_rejected(self):
        assert self.errors({"src": "org-type", "operation": "META-make-org-tyoe"}) == [
            "X1: Invalid operator identifier: META-make-org-tyoe"
        ]

    def test_operation_without_what_it_needs_is_rejected(self):
        assert self.errors({"src": "org-type", "operation": "map-options"}) == [
            "X1: map-options needs a value_map."
        ]

    def test_unknown_key_is_rejected(self):
        assert self.errors({"src": "a", "fields": ["b"]}) == [
            "X1: Unknown keys: fields"
        ]

    def test_when_hidden_must_name_a_source(self):
        assert self.errors({"src": "a", "when_hidden": {"b": "x"}}) == [
            'X1: "when_hidden": not a source of this rule: b'
        ]

    def test_extras_must_have_their_type(self):
        assert self.errors({"src": "a", "options": "API"}) == [
            'X1: "options" must be a list.'
        ]

    def test_input_type_must_be_one_of_idats(self):
        (error,) = self.errors({"src": "a", "input_type": "dropdown"})
        assert error.startswith("X1: input_type: ")
