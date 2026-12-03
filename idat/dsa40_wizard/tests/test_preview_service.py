from __future__ import annotations

import json

from django.test import SimpleTestCase, TestCase

from idat.dsa40_form_handler.forms import AdminConfigForm
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_wizard.services.preview import (
    build_application_preview,
    build_mapping_input,
    to_mapping_input_value,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory


class BuildApplicationPreviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        cls.vlopse = VlopseFactory.create(name="mastodon")
        for key, text, input_type in [
            ("m-name", "Full name", InputType.TEXT),
            ("m-country", "Country (ISO)", InputType.TEXT),
        ]:
            VlopseQuestionFactory.create(
                key=key, text=text, vlopse=cls.vlopse, input_type=input_type
            )

        for key, text, input_type in [
            ("first-name", "First Name", InputType.TEXT),
            ("last-name", "Last Name", InputType.TEXT),
            ("country", "Name of residency", InputType.ISO_3166_1),
        ]:
            DsaQuestionFactory.create(
                key=key, text=text, input_type=input_type, config=None
            )
        form = AdminConfigForm(
            {
                "vlopse": cls.vlopse.pk,
                "mappings": {
                    "m-name": {
                        "src": ["first-name", "last-name"],
                        "operation": "join-space",
                    },
                    "m-country": {"src": "country", "operation": "make-iso"},
                },
                "conditions": {},
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 2

    def build(self, answers: dict):
        types = {"country": InputType.ISO_3166_1}
        return build_application_preview(
            self.vlopse, build_mapping_input(answers, types)
        )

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

    def test_unanswered_questions_are_empty_not_errors(self):
        preview = self.build({"first-name": None, "last-name": None, "country": None})

        self.assertIsNone(preview.form["m-name"].value())
        self.assertEqual(preview.mapping_errors, {})
