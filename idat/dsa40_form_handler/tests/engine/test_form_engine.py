from __future__ import annotations

import hashlib
from typing import Any

import pytest
from django.core.management import call_command
from django.db.models import QuerySet
from django.test import TestCase

from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.schema import Answer, MappedAnswer
from idat.dsa40_form_handler.services.config_store import ConfigService
from idat.dsa40_form_handler.services.form_engine import FormService, TransformResult
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.users.tests.factories import UserFactory
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%EOF\n"


def compat(answers: dict[str, Any]) -> dict[str, Answer]:
    answers = {
        key: Answer(question_id=key, value=value) for key, value in answers.items()
    }
    return answers


def file_metadata(name: str = "cv.pdf", data: bytes = PDF_BYTES) -> dict:
    """Wizard metadata of a file as ClientFileField stores it"""
    return {
        "name": name,
        "size": len(data),
        "type": "application/pdf",
        "sha256": hashlib.sha256(data).hexdigest(),
    }


class TestEngineWithFixtures(TestCase):
    # TODO: Feels less and less valuable to do it with fixtures?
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

    def build(self, answers: dict[str, Any]) -> dict[Vlopse, TransformResult]:
        questionaire = self.form_service.build_questionaire(self.mastodon_qs)
        return self.form_service.transform(questionaire, answers)

    def test_answers_are_transformed_into_the_platforms_questions(self):
        answers = {"first-name": "Pirmin", "last-name": "Passugg", "country": "Germany"}
        answers = compat(answers)
        result = self.build(answers)[self.mastodon]


class TransformingQuestionaireTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        cls.user = UserFactory.create()
        cls.mastodon = VlopseFactory.create(name="Mastodon")
        cls.myspace = VlopseFactory.create(name="MySpace")
        cls.mastodon_config = VLOPSEMappingConfiguration.objects.create(
            vlopse=cls.mastodon
        )
        for target, source in [
            ("mastodon-email", "email"),
            ("mastodon-title", "title"),
        ]:
            MappingRule.objects.create(
                configuration=cls.mastodon_config, target=target, args=[source]
            )
        config = VLOPSEMappingConfiguration.objects.create(vlopse=cls.myspace)
        for target, source in [
            ("myspace-email", "email"),
            ("myspace-title", "title"),
        ]:
            MappingRule.objects.create(
                configuration=config, target=target, args=[source]
            )
        DsaQuestionFactory.create(
            key="cv",
            input_type=InputType.FILE_UPLOAD,
            config={"type": "file_upload", "types": [".pdf"]},
        )
        for target, text in [
            ("email", "Institutional e-mail"),
            ("title", "Project title"),
        ]:
            DsaQuestionFactory.create(key=target, text=text, input_type=InputType.TEXT)
        for target, vlopse, required in [
            ("mastodon-email", cls.mastodon, True),
            ("mastodon-title", cls.mastodon, False),
            ("myspace-email", cls.myspace, True),
            ("myspace-title", cls.myspace, True),
            ("myspace-cv", cls.myspace, False),
        ]:
            VlopseQuestionFactory.create(
                key=target, vlopse=vlopse, required=required, input_type=InputType.TEXT
            )
        cls.service = FormService()

    def build_result(self, **kwargs) -> dict[Vlopse, TransformResult]:
        questionaire = self.service.build_questionaire(Vlopse.objects.all())
        answers = kwargs.get(
            "answers",
            {
                "email": "a@x.org",
                "title": "",
                "cv": file_metadata(),
                "myspace-email": "tiktok@x.org",
            },
        )
        # FIXME: remove once unified
        answers = compat(answers)
        return self.service.transform(
            questionaire,
            answers=answers,
        )

    @pytest.mark.skip(reason="Needs clarification")
    def test_stores_platforms_answered_questions_overrides(self):
        answers = {
            "email": "a@x.org",
            "title": "wizard",
            "mastodon-email": "mastodon@x.org",
            "cv": file_metadata(),
        }
        result = self.build_result(answers=answers)

        answers = compat(answers)

        shared = result[self.mastodon].answers
        assert shared == answers

        assert result[self.mastodon].result == [
            MappedAnswer.model_validate({"question_id": k, "value": v})
            for k, v in {
                "mastodon-email": "mastodon@x.org",
                "mastodon-title": "wizard",
            }.items()
        ]

        assert result[self.myspace].result == {
            "tiktok-email": "a@x.org",
            "tiktok-title": "wizard",
        }
