# from __future__ import annotations
#
# import json
#
# import pytest
# from django.test import SimpleTestCase, TestCase
#
# from idat.dsa40_form_handler.forms import AdminConfigForm
# from idat.dsa40_form_handler.models import (
#     DSAQuestion,
#     InputType,
#     QuestionCategory,
#     VLOPSEMappingConfiguration,
#     VLOPSEQuestion,
# )
# from idat.dsa40_form_handler.tests.factories import (
#     DsaQuestionFactory,
#     VlopseQuestionFactory,
# )
# from idat.dsa40_form_handler.validation.config import VLOPSEConfiguration
# from idat.dsa40_wizard.services.preview import (
#     build_application_preview,
#     build_mapping_input,
#     describe_file,
#     to_mapping_input_value,
# )
# from idat.vlopse.models import Vlopse
# from idat.vlopse.tests.factories import VlopseFactory
#
#
# class MappingInputTests(SimpleTestCase):
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_unanswered_is_none(self):
#         for value in (None, "", "  ", [], {}):
#             with self.subTest(value=value):
#                 self.assertIsNone(to_mapping_input_value(value, InputType.TEXT))
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_country_code_becomes_the_name_make_iso_expects(self):
#         self.assertEqual(to_mapping_input_value("DE", InputType.ISO_3166_1), "Germany")
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_multi_select_is_joined(self):
#         self.assertEqual(
#             to_mapping_input_value(["Posts", "Comments"], InputType.MULTI_SELECT),
#             "Posts, Comments",
#         )
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_file_metadata_stays_json(self):
#         meta = {"name": "cv.pdf", "size": 1, "type": "application/pdf", "sha256": "a"}
#         self.assertEqual(
#             json.loads(to_mapping_input_value(meta, InputType.FILE_UPLOAD)), meta
#         )
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_file_answer_shows_its_name_and_size(self):
#         meta = {"name": "cv.pdf", "size": 2048, "type": "application/pdf"}
#         self.assertEqual(describe_file(json.dumps(meta)), "cv.pdf (2.0\xa0KB)")
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_unreadable_file_answer_is_shown_as_is(self):
#         self.assertEqual(describe_file("not json"), "not json")
#
#     @pytest.mark.skip(reason="Obsolete, move where relevant")
#     def test_build_mapping_input_uses_each_questions_input_type(self):
#         mapping_input = build_mapping_input(
#             {"country": "NL", "title": "Audit"}, {"country": InputType.ISO_3166_1}
#         )
#         self.assertEqual(
#             [(i.question_id, i.value) for i in mapping_input],
#             [("country", "Netherlands"), ("title", "Audit")],
#         )
#
#
# CONFIG = VLOPSEConfiguration.model_validate(
#     {
#         "mappings": {
#             "m-name": {"src": ["first-name", "last-name"], "operation": "join-space"},
#             "m-country": {"src": "country", "operation": "make-iso"},
#         },
#         "conditions": {},
#     }
# )
#
#
# class BuildApplicationPreviewTests(TestCase):
#     @classmethod
#     def setUpTestData(cls):
#         VLOPSEQuestion.objects.all().delete()
#         DSAQuestion.objects.all().delete()
#         Vlopse.objects.all().delete()
#         cls.vlopse = VlopseFactory.create(name="mastodon")
#         for key, text, input_type, required in [
#             ("m-name", "Full name", InputType.TEXT, True),
#             ("m-country", "Country (ISO)", InputType.TEXT, False),
#         ]:
#             VlopseQuestionFactory.create(
#                 key=key,
#                 text=text,
#                 vlopse=cls.vlopse,
#                 input_type=input_type,
#                 required=required,
#             )
#         for key, text, input_type in [
#             ("first-name", "First Name", InputType.TEXT),
#             ("last-name", "Last Name", InputType.TEXT),
#             ("country", "Name of residency", InputType.ISO_3166_1),
#         ]:
#             DsaQuestionFactory.create(key=key, text=text, input_type=input_type)
#         form = AdminConfigForm(
#             {
#                 "vlopse": cls.vlopse.pk,
#                 "mappings": {
#                     "m-name": {
#                         "src": ["first-name", "last-name"],
#                         "operation": "join-space",
#                     },
#                     "m-country": {"src": "country", "operation": "make-iso"},
#                 },
#                 "conditions": {},
#             }
#         )
#
#         assert form.is_valid(), form.errors.as_text()
#         model: VLOPSEMappingConfiguration = form.save()
#         assert model.mappings.count() == 2
#
#     def build(self, answers: dict):
#         types = {"country": InputType.ISO_3166_1}
#         dsa_questions = {
#             "first-name": DSAQuestion(
#                 key="first-name", text="First name", category=QuestionCategory.CONTACT
#             ),
#             "last-name": DSAQuestion(
#                 key="last-name", text="Last name", category=QuestionCategory.CONTACT
#             ),
#             # "country" is unknown: its key stands in for it
#         }
#         return build_application_preview(
#             self.vlopse, build_mapping_input(answers, types), dsa_questions
#         )
#
#     def values(self, preview) -> dict[str, str]:
#         return {f.key: f.value for f in preview.fields}
#
#     def errors(self, preview) -> dict[str, str]:
#         return {f.key: f.error for f in preview.fields if f.error}
#
#     def test_answers_are_transformed_into_the_platforms_questions(self):
#         preview = self.build(
#             {"first-name": "Pirmin", "last-name": "Passugg", "country": "DE"}
#         )
#
#         self.assertEqual(
#             self.values(preview), {"m-name": "Pirmin Passugg", "m-country": "DEU"}
#         )
#         self.assertEqual(self.errors(preview), {})
#
#     def test_unusable_answer_is_reported_with_the_question_text(self):
#         preview = self.build(
#             {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
#         )
#
#         self.assertEqual(
#             self.values(preview), {"m-name": "Pirmin Passugg", "m-country": None}
#         )
#         self.assertEqual(list(self.errors(preview)), ["m-country"])
#
#     @pytest.mark.skip(reason="Not yet implemented")
#     def test_unanswered_optional_questions_are_empty_not_errors(self):
#         preview = self.build(
#             {"first-name": "Pirmin", "last-name": "Passugg", "country": None}
#         )
#
#         self.assertIsNone(self.values(preview)["m-country"], "")
#         self.assertEqual(self.errors(preview), {})
#
#     # @pytest.mark.skip(reason="Not yet implemented")
#     def test_unanswered_required_questions_are_reported_as_errors(self):
#         preview = self.build({"first-name": None, "last-name": None, "country": "CH"})
#
#         self.assertEqual(list(self.errors(preview)), ["Full name"])
#
#     def test_partially_unanswered_required_questions_are_not_errors(self):
#         preview = self.build(
#             {"first-name": "Pirmin", "last-name": None, "country": "CH"}
#         )
#
#         self.assertEqual(self.values(preview), {"m-name": "Pirmin", "m-country": "CHE"})
#         self.assertEqual(self.errors(preview), {})
#
#     def test_fields_follow_the_mapping_order_and_name_their_sources(self):
#         preview = self.build({"first-name": "A", "last-name": "B", "country": "DE"})
#
#         contact = QuestionCategory.CONTACT.label
#         self.assertEqual(
#             [(f.key, f.sources) for f in preview.fields],
#             [
#                 ("m-name", [(contact, "First name"), (contact, "Last name")]),
#                 ("m-country", [("", "country")]),
#             ],
#         )
