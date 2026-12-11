from __future__ import annotations

import json
from unittest import mock

from django.test import SimpleTestCase, TestCase

from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    QuestionCategory,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.tests.factories import VlopseQuestionFactory
from idat.dsa40_form_handler.validation.config import VLOPSEConfiguration
from idat.dsa40_wizard.services.preview import (
    build_application_preview,
    build_mapping_input,
    describe_file,
    to_mapping_input_value,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory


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
        dsa_questions = {
            "first-name": DSAQuestion(
                key="first-name", text="First name", category=QuestionCategory.CONTACT
            ),
            "last-name": DSAQuestion(
                key="last-name", text="Last name", category=QuestionCategory.CONTACT
            ),
            # "country" is unknown: its key stands in for it
        }
        return build_application_preview(
            self.vlopse, build_mapping_input(answers, types), dsa_questions
        )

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

    def test_unusable_answer_is_reported_with_the_question_text(self):
        preview = self.build(
            {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
        )

        self.assertEqual(self.values(preview)["m-country"], "")
        self.assertEqual(list(self.errors(preview)), ["m-country"])

    def test_unanswered_questions_are_empty_not_errors(self):
        preview = self.build({"first-name": None, "last-name": None, "country": None})

        self.assertEqual(self.values(preview), {"m-name": "", "m-country": ""})
        self.assertEqual(self.errors(preview), {})

    def test_fields_follow_the_mapping_order_and_name_their_sources(self):
        preview = self.build({"first-name": "A", "last-name": "B", "country": "DE"})

        contact = QuestionCategory.CONTACT.label
        self.assertEqual(
            [(f.key, f.sources) for f in preview.fields],
            [
                ("m-name", [(contact, "First name"), (contact, "Last name")]),
                ("m-country", [("", "country")]),
            ],
        )
