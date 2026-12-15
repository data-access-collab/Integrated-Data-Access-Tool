from django.test import TestCase

from idat.dsa40_form_handler.models import DSAQuestion, InputType
from idat.dsa40_form_handler.services.question_seed import upsert_dsa_questions

LIST_CONFIG = {
    "type": "list",
    "entries": [{"key": "c-first", "width": "half"}, {"key": "c-last", "width": "half"}],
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
