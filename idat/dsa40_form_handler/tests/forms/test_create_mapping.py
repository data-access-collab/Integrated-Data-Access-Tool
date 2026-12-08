from __future__ import annotations

from django.test import TestCase
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.forms import AdminMappingRuleForm
from idat.dsa40_form_handler.models import MappingRule, VLOPSEMappingConfiguration
from idat.vlopse.tests.factories import VlopseFactory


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
        form = AdminMappingRuleForm(self.simple_mapping())
        before = self.config.mappings.count()

        assert form.is_valid(), form.errors
        model: MappingRule = form.save()
        assert model.configuration.mappings.count() == before + 1

    def test_complex_mapping_is_valid(self):
        form = AdminMappingRuleForm(self.complex_mapping())

        assert form.is_valid(), form.errors

    def test_configuration_has_to_exist(self):
        mapping = self.complex_mapping()
        mapping["configuration"] = "unknown"
        form = AdminMappingRuleForm(mapping)

        assert not form.is_valid()
        assert len(form.errors) == 1
        assert "configuration" in form.errors
        assert form.errors["configuration"][0] == _(
            "Select a valid choice. That choice is not one of the available choices."
        )

    def test_rule_with_extras_is_valid(self):
        form = AdminMappingRuleForm(
            {
                "rule": {"test1": {"src": "foo", "when_hidden": {"foo": "none"}}},
                "configuration": self.config.pk,
            }
        )

        assert form.is_valid(), form.errors
        model: MappingRule = form.save()
        assert model.when_hidden == {"foo": "none"}

    def test_invalid_extras_are_reported_on_the_rule(self):
        form = AdminMappingRuleForm(
            {
                "rule": {"test1": {"src": "foo", "input_type": "dropdown"}},
                "configuration": self.config.pk,
            }
        )

        assert not form.is_valid()
        assert list(form.errors) == ["rule"]
