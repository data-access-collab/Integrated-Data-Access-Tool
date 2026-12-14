from __future__ import annotations

import json
from unittest import mock

import pytest
from django.test import SimpleTestCase, TestCase

from idat.dsa40_form_handler.models import InputType, VLOPSEQuestion
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_form_handler.tests.factories import VlopseQuestionFactory
from idat.dsa40_form_handler.validation.config import VLOPSEConfiguration
from idat.dsa40_wizard.services.preview import (
    build_application_preview,
    build_mapping_input,
    to_mapping_input_value,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

form_service = FormService()


class MappingInputTests(SimpleTestCase):
    def test_unanswered_is_none(self):
        for value in (None, "", "  ", [], {}):
            with self.subTest(value=value):
                self.assertIsNone(to_mapping_input_value(value, InputType.TEXT))

    def test_file_metadata_stays_json(self):
        meta = {"name": "cv.pdf", "size": 1, "type": "application/pdf", "sha256": "a"}
        self.assertEqual(
            json.loads(to_mapping_input_value(meta, InputType.FILE_UPLOAD)), meta
        )


CONFIG = VLOPSEConfiguration.model_validate(
    {
        "mappings": {
            "m-name": {"src": ["first-name", "last-name"], "operation": "join-space"},
            "m-country": {"src": "country", "operation": "make-iso"},
        },
        "conditions": {},
    }
)


class BuildApplicationPreviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        cls.vlopse = VlopseFactory.create(name="mastodon")
        for key, text, input_type, required in [
            ("m-name", "Full name", InputType.TEXT, True),
            ("m-country", "Country (ISO)", InputType.TEXT, False),
        ]:
            VlopseQuestionFactory.create(
                key=key,
                text=text,
                vlopse=cls.vlopse,
                input_type=input_type,
                required=required,
            )

    def setUp(self):
        # stands in for reading mastodon.json; the lookup by name still runs
        self.enterContext(
            mock.patch(
                "idat.dsa40_form_handler.validation.config._load_json",
                return_value=CONFIG,
            )
        )

    def build(self, answers: dict):
        types = {"country": InputType.ISO_3166_1}
        mapping_input = build_mapping_input(answers, types)

        questionnaire = form_service.build_questionnaire(
            Vlopse.objects.filter(pk=self.vlopse.id)
        )
        result = form_service.transform_answers(questionnaire, mapping_input)

        return build_application_preview(result[self.vlopse])

    def test_answers_are_transformed_into_the_platforms_questions(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "DE"}
        )

        self.assertEqual(preview.form["m-name"].value(), "Pirmin Passugg")
        self.assertEqual(preview.form["m-country"].value(), "DEU")
        self.assertEqual(preview.mapping_errors, {})

    def test_unusable_answer_is_reported_with_the_question_text(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
        )

        self.assertIsNone(preview.form["m-country"].value())
        self.assertEqual(list(preview.mapping_errors), ["Country (ISO)"])

    @pytest.mark.skip(reason="Not yet implemented")
    def test_unanswered_questions_are_empty_not_errors(self):
        preview = self.build({"first-name": None, "last-name": None, "country": None})

        self.assertIsNone(preview.form["m-name"].value())
        self.assertEqual(preview.mapping_errors, {})

    @pytest.mark.skip(reason="Not implemented yet, will be once hidden_if is merged")
    def test_unanswered_optional_questions_are_empty_not_errors(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": None}
        )

        self.assertIsNone(preview.form["m-country"].value())
        self.assertEqual(preview.mapping_errors, {})

    @pytest.mark.skip(reason="Not yet implemented")
    def test_unanswered_required_questions_are_reported_as_errors(self):
        preview = self.build({"first-name": None, "last-name": None, "country": "CH"})

        self.assertEqual(list(preview.mapping_errors), ["Full name"])

    def test_partially_unanswered_required_questions_are_not_errors(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": None, "country": "CH"}
        )

        self.assertEqual(preview.form["m-name"].value(), "Pirmin")
        self.assertEqual(preview.mapping_errors, {})
