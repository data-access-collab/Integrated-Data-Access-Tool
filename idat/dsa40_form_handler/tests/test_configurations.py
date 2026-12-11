from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.core.management import call_command
from django.test import TestCase

from idat.dsa40_form_handler.models import (
    Condition,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.schema import Operator
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet


class TestConfiguration(TestCase):
    fixtures = ["mastodon"]

    @classmethod
    def setUpTestData(cls):
        cls.form_service = FormService()
        cls.config_service = ConfigService()
        call_command("load_mappings", "mastodon")

    @property
    def mastodon(self) -> Vlopse:
        return self.mastodon_qs.get()

    @property
    def mastodon_qs(self) -> QuerySet[Vlopse]:
        mastodon = Vlopse.objects.filter(name="mastodon")
        assert mastodon is not None, "Mastodon fixture needs to be loaded"
        return mastodon

    @property
    def mastodon_config(self) -> VLOPSEMappingConfiguration:
        mastodon = self.mastodon
        config = VLOPSEMappingConfiguration.objects.get(vlopse=mastodon)
        assert config is not None, "Mastodon fixture needs a mapping configuration"
        return config

    @pytest.mark.django_db
    def test_form_service_queries_database(self):
        rules = self.config_service.load_mapping(self.mastodon_qs)
        before = rules.num_rules

        MappingRule.objects.create(
            configuration=self.mastodon_config, target="doesntyetvalidate"
        )
        rules = self.config_service.load_mapping(self.mastodon_qs)
        assert before < rules.num_rules

    @pytest.mark.django_db
    def test_mastodon_fixture_is_fine(self):
        config = self.mastodon_config
        rules = config.mappings.all()
        assert rules.count() == 7

    @pytest.mark.django_db
    def test_adding_a_rule_changes_mapped_questions(self):
        questions = self.form_service.build_questionaire(
            self.mastodon_qs
        ).form_questions()
        num_questions = len(questions)
        assert num_questions > 0, "Mastodon should map to at least a few"

        VLOPSEQuestion.objects.create(key="test9", vlopse=self.mastodon)
        MappingRule.objects.create(
            configuration=self.mastodon_config, target="test9", args=["more-docs"]
        )

        questions = self.form_service.build_questionaire(
            self.mastodon_qs
        ).form_questions()
        assert num_questions + 1 == len(questions)

    @pytest.mark.django_db
    @pytest.mark.skip(reason="Not implemented yet")
    def test_invalid_change_does_not_break_question_mapping(self):
        pass

    @pytest.mark.django_db
    @pytest.mark.skip(reason="Not implemented yet")
    def test_changing_condition_gets_reflected_in_required_state(self):
        questions = self.form_service.build_questionaire(
            self.mastodon_qs
        ).form_questions()
        data_acc_end = next(req for q, req in questions if q.key == "data-acc-end")
        assert data_acc_end
        ...  # noqa: PIE790
        assert not data_acc_end

    @pytest.mark.django_db
    def test_conditions_are_available_via_fixture(self):
        assert Condition.objects.count() > 0

    @pytest.mark.django_db
    def test_conditions_are_loaded_from_database(self):
        def count() -> int:
            conditions = self.config_service.load_conditions(self.mastodon_qs)
            return sum(map(len, conditions.values()))

        before = count()
        Condition.objects.create(
            configuration=self.mastodon_config,
            target="whatever",
            applies_if=[
                {"question_id": "data-acc-start", "operator": "eq", "value": "x"}
            ],
        )
        assert before < count()

    @pytest.mark.django_db
    def test_changing_condition_gets_reflected(self):
        conditions = self.config_service.load_conditions(self.mastodon_qs)
        assert conditions["data-acc-end"][0].value == "1992-07-01"

        cond = Condition.objects.get(
            configuration=self.mastodon_config, target="data-acc-end"
        )
        cond.applies_if = [
            {
                "question_id": "data-acc-start",
                "operator": Operator.eq,
                "value": "1970-01-01",
            }
        ]
        cond.save()

        conditions = self.config_service.load_conditions(self.mastodon_qs)
        assert conditions["data-acc-end"][0].value == "1970-01-01"
