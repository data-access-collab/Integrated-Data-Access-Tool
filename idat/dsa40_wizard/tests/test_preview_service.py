from __future__ import annotations

import json

import pytest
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

    def test_not_asked_questions_are_marked_with_their_default(self):
        mapping_input = build_mapping_input(
            {"collab-binary": "No", "collab-list": "", "org-role-other": "stale"},
            {},
            {
                "collab-list": "No collaborations are planned",
                "org-role-other": "",
                "x": "",
            },
        )

        self.assertTrue(all(key == i.question_id for key, i in mapping_input.items()))
        self.assertEqual(
            [
                (i.question_id, i.value, i.hidden, i.when_hidden)
                for i in mapping_input.values()
            ],
            [
                ("collab-list", None, True, "No collaborations are planned"),
                ("org-role-other", None, True, None),
                ("x", None, True, None),
                ("collab-binary", "No", False, None),
            ],
        )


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

        self.assertEqual(preview.mapping_errors, {})
        self.assertEqual(preview.form["m-name"].value(), "Pirmin Passugg")
        self.assertEqual(preview.form["m-country"].value(), "DEU")

    def test_question_show_when_hid_sends_its_when_hidden_value(self):
        # not asked: the platform receives the question's when_hidden ("CH"),
        # transformed like an answer
        mapping_input = build_mapping_input(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "DE"},
            {"country": InputType.ISO_3166_1},
            {"country": "CH"},
        )
        preview = build_application_preview(self.vlopse, mapping_input)

        self.assertEqual(preview.mapping_errors, {})
        self.assertEqual(preview.form["m-country"].value(), "CHE")

    def test_unusable_answer_is_reported_with_the_question_text(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
        )

        self.assertIsNone(preview.form["m-country"].value())
        self.assertEqual(list(preview.mapping_errors), ["Country (ISO)"])

    @pytest.mark.skip(reason="Not yet implemented")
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
