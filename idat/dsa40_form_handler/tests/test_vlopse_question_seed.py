from __future__ import annotations
import pytest

from django.test import SimpleTestCase, TestCase

from idat.dsa40_applications.models import AccessApplication, VLOPSEAnswer
from idat.dsa40_applications.tests.factories import AccessCaseFactory
from idat.dsa40_form_handler.models import VLOPSEQuestion
from idat.dsa40_form_handler.services.vlopse_question_seed import (
    SeedConflictError,
    input_fields,
    load_files,
    question_fields,
    reseed_vlopse_questions,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory


def entry(
    key: str = "Q1",
    text: str = "Question",
    kind: str = "free form",
    options: str = "",
    required: str = "TRUE",
) -> dict:
    return {
        "id": key,
        "Question": text,
        "Type": kind,
        "Options": options,
        "Required": required,
        "Details": None,
        "category": "Researcher",
    }


class InputFieldsTests(SimpleTestCase):
    def test_options_split_on_semicolons_without_empty_ones(self):
        self.assertEqual(
            input_fields(entry(kind="multi-select", options="Low; Middle; High;")),
            {
                "input_type": "multi_select",
                "config": {
                    "type": "selection",
                    "options": ["Low", "Middle", "High"],
                    "multiple": True,
                },
            },
        )

    def test_country_lists_are_country_selects(self):
        for options in (
            "[Global Countries]",
            "[EU Countries]",
            "<COUNTRY_LIST>",
            "[EEA Countries: EU27 + Iceland]; * None of the below *",
        ):
            with self.subTest(options=options):
                self.assertEqual(
                    input_fields(entry(kind="selection", options=options)),
                    {"input_type": "iso-3166-1", "config": {"type": "iso-3166-1"}},
                )

    def test_a_consent_is_yes_or_no(self):
        fields = input_fields(entry(kind="selection", options="I agree"))
        self.assertEqual(fields["config"]["options"], ["Yes", "No"])

    def test_a_selection_without_options_is_asked_as_text(self):
        for options in ("", "New Research Program Application"):
            with self.subTest(options=options):
                self.assertEqual(
                    input_fields(entry(kind="selection", options=options)),
                    {"input_type": "text", "config": None},
                )

    def test_other_types_ignore_options(self):
        self.assertEqual(
            input_fields(entry(kind="file upload", options="Yes; No")),
            {"input_type": "file_upload", "config": None},
        )
        self.assertEqual(
            input_fields(entry(kind="selection", options="[Date]")),
            {"input_type": "date_select", "config": None},
        )

    def test_unknown_type_raises(self):
        with self.assertRaises(ValueError):
            input_fields(entry(kind="slider"))

    def test_only_false_is_optional(self):
        self.assertEqual(
            [
                question_fields(entry(required=r))["required"]
                for r in ("TRUE", "N/A", "FALSE")
            ],
            [True, True, False],
        )

    def test_installed_fixtures_parse(self):
        files = load_files()
        self.assertIn("google", files)
        for name, entries in files.items():
            for e in entries:
                with self.subTest(platform=name, key=e["id"]):
                    question_fields(e)


class ReseedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create(name="Seedbook")

    def reseed(self, entries: list[dict], **files):
        return reseed_vlopse_questions(
            Vlopse, VLOPSEQuestion, VLOPSEAnswer, {"seedbook": entries, **files}
        )

    def question(self, key: str, text: str = "Question") -> VLOPSEQuestion:
        return VLOPSEQuestion.objects.create(key=key, text=text, vlopse=self.vlopse)

    def answer(self, question: VLOPSEQuestion) -> None:
        case = AccessCaseFactory.create(vlopse=self.vlopse)
        VLOPSEAnswer.objects.create(
            application=AccessApplication.objects.create(access_case=case),
            question=question,
        )

    @pytest.mark.skip(reason="fixme")
    def test_updates_creates_and_deletes_by_key(self):
        kept = self.question("SB1", "Old text")
        self.question("SB9")

        result = self.reseed(
            [entry("SB1", "New text"), entry("SB2", kind="selection", options="A; B")],
            nowhere=[entry("NW1")],
        )

        self.assertEqual(
            (result.created, result.updated, result.deleted, result.skipped),
            (1, 1, 1, ["nowhere"]),
        )
        questions = VLOPSEQuestion.objects.filter(vlopse=self.vlopse).order_by("key")
        self.assertEqual([q.key for q in questions], ["SB1", "SB2"])
        kept.refresh_from_db()  # same row: answers and wizard infos stay linked
        self.assertEqual(kept.text, "New text")
        self.assertEqual(questions[1].config["options"], ["A", "B"])

    @pytest.mark.skip(reason="fixme")
    def test_answers_unchanged_question_keeps_them(self):
        self.answer(self.question("SB1", "Same"))

        self.reseed([entry("SB1", "Same")])

        self.assertEqual(VLOPSEAnswer.objects.get().question.key, "SB1")

    def test_refuses_when_answers_would_change_question(self):
        for change in ("removed", "asked differently"):
            with self.subTest(change=change):
                VLOPSEAnswer.objects.all().delete()
                VLOPSEQuestion.objects.all().delete()
                self.answer(self.question("SB1", "Organisation type"))
                new = [] if change == "removed" else [entry("SB1", "Country")]

                with self.assertRaisesMessage(
                    SeedConflictError, f"SB1 has answers and is {change}"
                ):
                    self.reseed([*new, entry("SB2")])
                # nothing changed
                self.assertEqual(
                    list(VLOPSEQuestion.objects.values_list("key", "text")),
                    [("SB1", "Organisation type")],
                )

    def test_refuses_a_key_of_another_platform(self):
        VLOPSEQuestion.objects.create(
            key="SB1", text="Q", vlopse=VlopseFactory.create(name="Other")
        )
        with self.assertRaisesMessage(
            SeedConflictError, "SB1 belongs to another platform"
        ):
            self.reseed([entry("SB1")])


class MigratedQuestionsTests(TestCase):
    """Migration 0011 reseeded the platforms from fixtures/vlopse_questions/."""

    def test_google_asks_the_split_funding_questions(self):
        keys = set(
            VLOPSEQuestion.objects.filter(vlopse__name="Google").values_list(
                "key", flat=True
            )
        )
        self.assertLessEqual({"G24a", "G24b", "G24c", "G25a", "G31a", "G46a"}, keys)
        self.assertNotIn("G24", keys)

    def test_meta_follows_the_forms_numbering(self):
        meta = VLOPSEQuestion.objects.filter(vlopse__name="Meta")
        # in idat's old numbering M13 was the organisation type
        self.assertEqual(meta.get(key="M13").text, "Organization country")
        self.assertFalse(meta.filter(key="M31").exists())
