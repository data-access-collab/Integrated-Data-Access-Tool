# from __future__ import annotations
#
# import pytest
# from django.db.models import QuerySet
# from django.test import TestCase
#
# from idat.dsa40_form_handler.forms import AdminConfigForm
# from idat.dsa40_form_handler.models import (
#     DSAQuestion,
#     InputType,
#     VLOPSEMappingConfiguration,
#     VLOPSEQuestion,
# )
# from idat.dsa40_form_handler.schema import Answer
# from idat.dsa40_form_handler.services.form_engine import FormService
# from idat.dsa40_form_handler.tests.factories import (
#     DsaQuestionFactory,
#     VlopseQuestionFactory,
# )
# from idat.dsa40_form_handler.validation.questionaire import Questionaire
# from idat.vlopse.models import Vlopse
# from idat.vlopse.tests.factories import VlopseFactory
#
#
#
# class QuestionaireTransformationTests(TestCase):
#     @classmethod
#     def setUpTestData(cls):
#         VLOPSEQuestion.objects.all().delete()
#         DSAQuestion.objects.all().delete()
#         Vlopse.objects.all().delete()
#         cls.vlopse = VlopseFactory.create(name="mastodon")
#         for key, text, input_type in [
#             ("m-name", "Full name", InputType.TEXT),
#             ("m-country", "Country (ISO)", InputType.TEXT),
#         ]:
#             VlopseQuestionFactory.create(
#                 key=key, text=text, vlopse=cls.vlopse, input_type=input_type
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
#                     "m-country": {"src": "country", "operation": "name-to-iso"},
#                 },
#                 "conditions": {},
#             }
#         )
#
#         assert form.is_valid(), form.errors.as_text()
#         model: VLOPSEMappingConfiguration = form.save()
#         cls.service = FormService()
#         assert model.mappings.count() == 2
#
#     def build(self, answers: dict[str, Answer]):
#         questionaire = self.service.build_questionaire(self.vlopse)
#         return questionaire
#
#
# class BuildQuestionaireTests(TestCase):
#     @classmethod
#     def setUpTestData(cls):
#         VLOPSEQuestion.objects.all().delete()
#         DSAQuestion.objects.all().delete()
#         Vlopse.objects.all().delete()
#         cls.vlopse = Vlopse.objects.create(name="mastodon")
#         cls.service = FormService()
#
#     def build(self, vlopse: QuerySet[Vlopse] | None = None) -> Questionaire:
#         qs = vlopse or Vlopse.objects.all()
#         questionaire = self.service.build_questionaire(qs)
#         return questionaire
#
#     def test_answers_are_transformed_into_the_platforms_questions(self):
#         answers = {"first-name": "Pirmin", "last-name": "Passugg", "country": "Germany"}
#         questionaire = self.build()
#         assert questionaire.vlopse_qs.first() == self.vlopse
#         form_service.transform(questionaire)
#
#         # # preview = questionaire.dsa_questions_dict()
#         # preview = self.service.transform(
#         #     questionaire,
#         #     {
#         #         key: Answer(question_id=key, value=value)
#         #         for key, value in answers.items()
#         #     },
#         # )
#         # preview = preview[self.vlopse]
#         # return preview
#         # # return build_application_preview(self.vlopse, answers)
#         # # return build_application_preview(
#         # #     self.vlopse, build_mapping_input(answers, types)
#         # # )
#
#         # self.assertEqual(questionaire.form["m-name"].value, "Pirmin Passugg")
#         # self.assertEqual(questionaire.form["m-country"].value, "DEU")
#         # self.assertEqual(questionaire.mapping_errors, {})
#
#     @pytest.mark.skip(reason="Should probably adjust the interface here?")
#     def test_unusable_answer_is_reported_with_the_question_text(self):
#         preview = self.build(
#             {"first-name": "Pirmin", "last-name": "Passugg", "country": "XX"}
#         )
#
#         assert preview.form["m-country"].value is None
#         assert preview.mapping_errors == ["Country (ISO)"]
#
#     @pytest.mark.skip(reason="Should probably adjust the interface here?")
#     def test_unanswered_questions_are_empty_not_errors(self):
#         preview = self.build({"first-name": None, "last-name": None, "country": None})
#
#         self.assertIsNone(preview.form["m-name"].value)
#         assert preview.mapping_errors == {}
