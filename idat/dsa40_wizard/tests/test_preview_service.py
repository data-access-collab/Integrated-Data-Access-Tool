from __future__ import annotations

import pytest
from django.test import TestCase

from idat.dsa40_form_handler.forms import AdminConfigForm
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_wizard.services.preview import (
    build_application_preview,
    build_mapping_input,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

form_service = FormService()


class BuildApplicationPreviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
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
        for key, text, input_type in [
            ("first-name", "First Name", InputType.TEXT),
            ("last-name", "Last Name", InputType.TEXT),
            ("country", "Name of residency", InputType.ISO_3166_1),
        ]:
            DsaQuestionFactory.create(key=key, text=text, input_type=input_type)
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
        # TODO: das anpassen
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

        self.assertEqual(preview.mapping_errors, {})
        self.assertEqual(preview.form["m-name"].value(), "Pirmin Passugg")
        self.assertEqual(preview.form["m-country"].value(), "DEU")

    def test_unusable_answer_is_reported_with_the_question_text(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
        )

        self.assertIsNone(preview.form["m-country"].value())
        self.assertEqual(list(preview.mapping_errors), ["Country (ISO)"])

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
