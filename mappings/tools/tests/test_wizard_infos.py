"""Tests for the help export as idat WizardInfo records (export_idat.wizard_infos_export).

    python3 -m unittest discover -s mappings/tools/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import export_idat  # noqa: E402


def data() -> dict:
    return {"platforms": [{"slug": "linkedin", "name": "LinkedIn"}],
            "categories": [{"key": "research_project"}, {"key": "contact_details"}]}


class PlainTextTests(unittest.TestCase):
    def test_markup_becomes_plain_text(self):
        self.assertEqual(
            export_idat.plain_text("**Not** *in* [Art. 40](https://eur-lex.europa.eu)\n- item"),
            "Not in Art. 40 (https://eur-lex.europa.eu)\n- item")

    def test_bare_link_keeps_the_url_once(self):
        self.assertEqual(export_idat.plain_text("[https://x.eu](https://x.eu)"), "https://x.eu")


class WizardInfosTests(unittest.TestCase):
    def export(self, help_: dict) -> tuple[list[dict], list[str]]:
        warn: list[str] = []
        return export_idat.wizard_infos_export(data(), {"sections": {}, "questions": {}, **help_}, warn), warn

    def test_cards_get_an_idat_tone_and_a_title(self):
        cards = [{"tone": t, "body": t} for t in ("requirement", "pitfall", "tip", "community")]
        infos, _ = self.export({"questions": {"rq": {"cards": cards, "tips": []}}})
        self.assertEqual([(i["tone"], i["title"]) for i in infos], [
            ("neutral", "What's required"), ("insight", "Common pitfall"), ("info", "Tip"),
            ("info", "Community insight")])
        self.assertTrue(all(i["presentation"] == "card" and i["dsa_questions"] == ["rq"] for i in infos))

    def test_platform_card_names_the_platform_and_appends_the_source(self):
        card = {"tone": "pitfall", "platform": "linkedin", "body": "At most 250 characters.",
                "footer": "Source: LinkedIn form", "url": "https://linkedin.com/form"}
        [info], _ = self.export({"questions": {"rq": {"cards": [card]}}})
        self.assertEqual(info["title"], "LinkedIn · Common pitfall")
        self.assertEqual(info["body"], "At most 250 characters.\n\nSource: LinkedIn form\nhttps://linkedin.com/form")
        self.assertEqual(info["platform"], "linkedin")

    def test_tips_are_accordions_after_the_cards(self):
        entry = {"cards": [{"tone": "tip", "body": "c"}],
                 "tips": [{"title": "Why?", "body": "Because.", "source": "FAQ"}]}
        card, tip = self.export({"sections": {"research_project": entry}})[0]
        self.assertEqual((tip["presentation"], tip["tone"], tip["title"]), ("accordion", "", "Why?"))
        self.assertEqual(tip["body"], "Because.\n\nSource: FAQ")
        self.assertEqual(tip["sections"], ["research_project"])
        self.assertLess(card["order"], tip["order"])

    def test_same_text_on_several_targets_is_one_record(self):
        card = {"tone": "tip", "body": "Same", "suggested": True}
        infos, _ = self.export({"questions": {"a": {"cards": [card]}, "b": {"cards": [card]}}})
        self.assertEqual(len(infos), 1)
        self.assertEqual(infos[0]["dsa_questions"], ["a", "b"])
        self.assertTrue(infos[0]["suggested"])

    def test_unknown_section_is_left_out_with_a_warning(self):
        infos, warn = self.export({"sections": {"nope": {"cards": [{"tone": "tip", "body": "x"}]}}})
        self.assertEqual(infos, [])
        self.assertIn("nope", warn[0])


if __name__ == "__main__":
    unittest.main()
