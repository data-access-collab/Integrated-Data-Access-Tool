from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.test import TestCase
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.forms import (
    ConditionForm,
    ConfigForm,
    MappingRuleForm,
)
from idat.dsa40_form_handler.models import VLOPSEMappingConfiguration
from idat.vlopse.tests.factories import VlopseFactory

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import Condition, MappingRule


# TODO(beta) below
@pytest.mark.skip("unify with tests in suubfolder")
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


# TODO(beta) below
@pytest.mark.skip("unify with tests in suubfolder")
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
                "mappings": {"test1": {"src": [], "operation": "foobar"}},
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
                    "test1": {"src": [], "operation": "foo"},
                    "test2": {"src": [], "operation": "bar"},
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


# TODO(beta) below
@pytest.mark.skip("unify with tests in suubfolder")
class TestMappingCreationForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()
        cls.config = VLOPSEMappingConfiguration.objects.create(vlopse_id=cls.vlopse.pk)

    def simple_mapping(self):
        return {"rule": {"test1": "test2"}, "configuration": self.config.pk}

    def complex_mapping(self):
        return {
            "rule": {"test1": {"src": ["foo", "bar"], "operation": "baz"}},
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
