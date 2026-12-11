from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.test import TestCase
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.forms import AdminConditionForm
from idat.dsa40_form_handler.models import VLOPSEMappingConfiguration
from idat.vlopse.tests.factories import VlopseFactory

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import Condition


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
        form = AdminConditionForm(self.condition())

        assert form.is_valid(), form.errors
        condition: Condition = form.save()
        assert condition.applies_if == self.CHECKS

    def test_target_and_configuration_are_saved(self):
        form = AdminConditionForm(self.condition())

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

        assert not AdminConditionForm(data).is_valid()

    @pytest.mark.skip(reason="Not implemented yet")
    def test_non_existant_dsa_question_raises(self):
        data = self.condition()
        data["condition"] = {
            "doesntexist": [
                {"question_id": "test1", "operator": "eq", "value": "some_value"}
            ]
        }

        assert not AdminConditionForm(data).is_valid()

    def test_checks_need_all_keys(self):
        data = self.condition()
        data["condition"] = {"dsa1": [{"question_id": "test1"}]}

        assert not AdminConditionForm(data).is_valid()

    def test_vlopse_configuration_has_to_exist(self):
        data = self.condition()
        data["configuration"] = "unknown-configuration"
        form = AdminConditionForm(data)

        assert not form.is_valid()
        assert len(form.errors) == 1
        assert form.errors["configuration"][0] == _(
            "Select a valid choice. That choice is not one of the available choices."
        )
