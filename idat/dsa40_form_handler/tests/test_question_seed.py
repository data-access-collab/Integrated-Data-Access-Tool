from django.test import TestCase

from idat.dsa40_form_handler.models import DSAQuestion, InputType
from idat.dsa40_form_handler.services.question_seed import upsert_dsa_questions

LIST_CONFIG = {
    "type": "list",
    "entries": [
        {"key": "c-first", "width": "half"},
        {"key": "c-last", "width": "half"},
    ],
    "noun": "researcher",
    "add_label": "Add researcher",
    "name_from": ["c-first", "c-last"],
}


class QuestionSeedTests(TestCase):
    def test_upserts_questions_with_list_config(self):
        DSAQuestion.objects.create(key="seed-a", text="old")
        entries = [
            {"id": "seed-a", "text_en": "A", "category": "general", "type": "text"},
            {
                "id": "seed-list",
                "text_en": "List",
                "category": "collaboration",
                "type": "list",
                "list": LIST_CONFIG,
                "show_when": {"question": "seed-a", "values": ["Yes"]},
                "when_hidden": "None",
            },
        ]
        self.assertEqual(upsert_dsa_questions(DSAQuestion, entries), (1, 1))
        self.assertEqual(DSAQuestion.objects.get(key="seed-a").text, "A")
        seeded = DSAQuestion.objects.get(key="seed-list")
        self.assertEqual(seeded.input_type, InputType.LIST)
        self.assertEqual(seeded.config["noun"], "researcher")
        self.assertEqual(seeded.when_hidden, "None")


class TextConfigSeedTests(TestCase):
    def test_long_text_keeps_limits_and_placeholder(self):
        entries = [
            {
                "id": "seed-summary",
                "text_en": "Summary",
                "category": "research_project",
                "type": "long_text",
                "validation": {"min_chars": 100, "max_chars": 1500, "format": "x"},
                "placeholder": "  What do you want to find out?  ",
            },
            {
                "id": "seed-plain",
                "text_en": "Plain",
                "category": "general",
                "type": "text",
            },
        ]
        upsert_dsa_questions(DSAQuestion, entries)

        summary = DSAQuestion.objects.get(key="seed-summary")
        self.assertEqual(summary.input_type, InputType.LONG_TEXT)
        self.assertEqual(
            summary.config,
            {
                "type": "long_text",
                "min_length": 100,
                "max_length": 1500,
                "placeholder": "What do you want to find out?",
            },
        )
        self.assertEqual(DSAQuestion.objects.get(key="seed-plain").config, {})
