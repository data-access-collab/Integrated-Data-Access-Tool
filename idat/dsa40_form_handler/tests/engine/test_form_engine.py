from __future__ import annotations

import pytest
from django.core.management import call_command
from django.db.models import QuerySet
from django.test import TestCase

from idat.dsa40_form_handler.models import (
    MappingRule,
    VLOPSEMappingConfiguration,
)
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.vlopse.models import Vlopse


class TestEngine(TestCase):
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
            configuration=self.mastodon_config, target="whatever"
        )
        rules = self.config_service.load_mapping(self.mastodon_qs)
        assert before < rules.num_rules
