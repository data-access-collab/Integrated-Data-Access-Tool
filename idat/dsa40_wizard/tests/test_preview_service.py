from __future__ import annotations

import json

import pytest
from django.test import SimpleTestCase, TestCase

from idat.dsa40_form_handler.forms import ConfigForm
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    QuestionCategory,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_form_handler.validation.config import VLOPSEConfiguration
from idat.dsa40_wizard.services.preview import (
    build_application_preview,
    build_mapping_input,
    describe_file,
    to_mapping_input_value,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

# TODO(beta): objectless form service + config store
form_service = FormService()


@pytest.mark.skip(reason="Move to form handler")
class MappingInputTests(SimpleTestCase):
    def test_unanswered_is_none(self):
        for value in (None, "", "  ", [], {}):
            with self.subTest(value=value):
                self.assertIsNone(to_mapping_input_value(value, InputType.TEXT))

    def test_country_code_becomes_the_name_make_iso_expects(self):
        self.assertEqual(to_mapping_input_value("DE", InputType.ISO_3166_1), "Germany")

    def test_multi_select_is_joined(self):
        self.assertEqual(
            to_mapping_input_value(["Posts", "Comments"], InputType.MULTI_SELECT),
            "Posts, Comments",
        )

    def test_file_metadata_stays_json(self):
        meta = {"name": "cv.pdf", "size": 1, "type": "application/pdf", "sha256": "a"}
        self.assertEqual(
            json.loads(to_mapping_input_value(meta, InputType.FILE_UPLOAD)), meta
        )

    def test_file_answer_shows_its_name_and_size(self):
        meta = {"name": "cv.pdf", "size": 2048, "type": "application/pdf"}
        self.assertEqual(describe_file(json.dumps(meta)), "cv.pdf (2.0\xa0KB)")

    def test_unreadable_file_answer_is_shown_as_is(self):
        self.assertEqual(describe_file("not json"), "not json")

    def test_build_mapping_input_uses_each_questions_input_type(self):
        mapping_input = build_mapping_input(
            {"country": "NL", "title": "Audit"}, {"country": InputType.ISO_3166_1}
        )
        self.assertEqual(
            [(i.question_id, i.value) for i in mapping_input],
            [("country", "Netherlands"), ("title", "Audit")],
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
        cls.service = FormService()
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
        for key, text, input_type, category in [
            ("first-name", "First name", InputType.TEXT, QuestionCategory.CONTACT),
            ("last-name", "Last name", InputType.TEXT, QuestionCategory.CONTACT),
            (
                "country",
                "Name of residency",
                InputType.ISO_3166_1,
                QuestionCategory.GENERAL,
            ),
        ]:
            DsaQuestionFactory.create(
                key=key, text=text, input_type=input_type, category=category
            )
        cls._set_mapping(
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

    @classmethod
    def _set_mapping(cls, mapping: dict):
        VLOPSEMappingConfiguration.objects.all().delete()

        # TODO: Deprecated form, modify
        form = ConfigForm(mapping)

        assert form.is_valid(), form.errors.as_text()
        form.save()

    def build(self, answers: dict):
        # TODO: das anpassen
        types = {"country": InputType.ISO_3166_1}
        mapping_input = build_mapping_input(answers, types)

        questionnaire = form_service.build_questionnaire(
            Vlopse.objects.filter(pk=self.vlopse.id)
        )
        result = form_service.transform_answers(questionnaire, mapping_input)

        return build_application_preview(result[self.vlopse], mapping_input)

    def values(self, preview) -> dict[str, str]:
        return {f.key: f.value for f in preview.fields}

    def errors(self, preview) -> dict[str, str]:
        return {f.key: f.error for f in preview.fields if f.error}

    def test_answers_are_transformed_into_the_platforms_questions(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "DE"}
        )

        self.assertEqual(
            self.values(preview), {"m-name": "Pirmin Passugg", "m-country": "DEU"}
        )
        self.assertEqual(self.errors(preview), {})

    @pytest.mark.skip(reason="Needs integration")
    # TODO(beta)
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

        self.assertEqual(self.values(preview)["m-country"], None)
        self.assertEqual(list(self.errors(preview)), ["m-country"])

    @pytest.mark.skip(reason="Not implemented yet, will be once hidden_if is merged")
    def test_unanswered_optional_questions_are_empty_not_errors(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": None}
        )

        self.assertEqual(self.values(preview), {"m-name": "", "m-country": ""})
        self.assertEqual(self.errors(preview), {})

    # TODO(beta): adjust to new self.values self arerors helpers
    @pytest.mark.skip(reason="Needs integration")
    def test_fields_follow_the_mapping_order_and_name_their_sources(self):
        self._set_mapping(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {
                    "m-name": {
                        "src": ["first-name", "last-name"],
                        "operation": "join-space",
                    },
                    "m-country": {"src": "unknown", "operation": "make-iso"},
                },
                "conditions": {},
            }
        )
        preview = self.build({"first-name": "A", "last-name": "B", "country": "DE"})

        contact = QuestionCategory.CONTACT.label
        self.assertEqual(
            [(f.key, f.sources) for f in preview.fields],
            [
                ("m-name", [(contact, "First name"), (contact, "Last name")]),
                ("m-country", [("", "unknown")]),
            ],
        )
        self.assertEqual(preview.form["m-name"].value(), "Pirmin")
        self.assertEqual(preview.mapping_errors, {})
