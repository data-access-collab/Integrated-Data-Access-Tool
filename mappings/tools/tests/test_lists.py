"""Tests for lists (card, platform "list"), the organisation scope and tools/lists_v2.py.

    python3 -m unittest discover -s mappings/tools/tests
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gt  # noqa: E402
import lists_v2  # noqa: E402


def old_data() -> dict:
    """A small file in the shape before lists_v2."""
    main = lambda key, **kw: {"key": key, "text": key, "category": "general", "input_type": "text", "options": [],  # noqa: E731
                              "granularity": "general", **kw}
    return {
        "main_questions": [
            main("email-inst", prefill="profile.email_inst"), main("org-name", prefill="affiliation.organisation"),
            main("org-role"), main("org-type", input_type="selection"),
            main("collab-list", items=["collab-first-name", "collab-email"]),
            main("collab-first-name"), main("collab-email", like="email-inst"),
            main("funding-sources", items=["funding-amount"]), main("funding-amount"),
        ],
        "profile_fields": [
            {"scope": "profile", "key": "email_inst", "label": "E-mail", "input_type": "text"},
            {"scope": "affiliation", "key": "organisation", "label": "Organisation", "input_type": "text"},
            {"scope": "affiliation", "key": "position", "label": "Position", "input_type": "text"},
            {"scope": "affiliation", "key": "country", "label": "Country", "input_type": "iso-3166-1"},
            {"scope": "profile", "key": "country", "label": "Your country", "input_type": "iso-3166-1",
             "same_as": "affiliation.country", "same_as_toggle": "location"},
        ],
        "platforms": [{"slug": "google", "name": "Google", "questions": [
            {"key": "G44", "src": ["collab-list"], "resolution": "mapped",
             "fields": {"collab-list": ["collab-first-name"]}, "per_item": True, "max_items": 9},
            {"key": "T16", "src": ["funding-sources"], "resolution": "mapped", "fields": {"funding-sources": []}, "note": "x"},
            {"key": "A13", "src": ["org-name"], "resolution": "mapped", "fields_suggested": False},
        ]}],
    }


def errors_about(data: dict) -> list[str]:
    errs: list[str] = []
    gt.validate_items(data, errs)
    return errs


class Migration(unittest.TestCase):
    def setUp(self):
        self.data = old_data()
        lists_v2.migrate(self.data, [])
        self.m = gt.mains_by_key(self.data)
        self.q = {q["key"]: q for q in self.data["platforms"][0]["questions"]}

    def test_lists_get_a_card(self):
        lst = self.m["collab-list"]
        self.assertEqual(lst["input_type"], "list")
        self.assertNotIn("items", lst)
        self.assertEqual(gt.list_items(lst), ["collab-first-name", "collab-email"])
        self.assertEqual(lst["card"]["questions"][0], {"key": "collab-first-name", "width": "half"})
        self.assertTrue(lst["link_people"])
        self.assertEqual(lst["card"]["name_from"], ["collab-first-name"])  # collab-last-name is no item here
        self.assertEqual(lst["card"]["noun"], "researcher")
        self.assertNotIn("title", lst["card"])
        self.assertNotIn("link_people", self.m["funding-sources"])
        self.assertEqual(gt.item_of(self.data)["funding-amount"], "funding-sources")

    def test_platform_questions_get_one_list_object(self):
        self.assertEqual(self.q["G44"]["list"], {"key": "collab-list", "items": ["collab-first-name"], "mode": "per-item", "max": 9})
        for k in ("fields", "per_item", "max_items"):
            self.assertNotIn(k, self.q["G44"])
        # [] was never decided: null plus a CHECK note, the old note kept
        self.assertIsNone(self.q["T16"]["list"]["items"])
        self.assertTrue(self.q["T16"]["note"].startswith("CHECK") and self.q["T16"]["note"].endswith("; x"))
        self.assertNotIn("fields_suggested", self.q["A13"])
        self.assertNotIn("list", self.q["A13"])

    def test_organisation_scope(self):
        ids = gt.profile_field_ids(self.data)
        self.assertIn("organisation.name", ids)
        self.assertNotIn("affiliation.organisation", ids)
        self.assertEqual(self.m["org-name"]["prefill"], "organisation.name")
        self.assertEqual(self.m["org-type"]["prefill"], "organisation.type")
        self.assertTrue(self.m["org-type"]["prefill_suggested"])
        self.assertEqual(self.m["org-role"]["prefill"], "affiliation.position")
        prof_country = next(f for f in self.data["profile_fields"] if f["scope"] == "profile" and f["key"] == "country")
        self.assertEqual(prof_country["same_as"], "organisation.country")

    def test_like_chain(self):
        self.assertEqual(gt.like_chain(self.data, "collab-email"), ["collab-email", "email-inst", "profile.email_inst"])
        self.assertEqual(gt.like_chain(self.data, "collab-first-name"), ["collab-first-name"])

    def test_valid_and_idempotent(self):
        self.assertEqual(errors_about(self.data), [])
        again = copy.deepcopy(self.data)
        log: list[str] = []
        lists_v2.migrate(again, log)
        self.assertEqual(again, self.data)
        self.assertEqual(log, [])


class Validation(unittest.TestCase):
    def setUp(self):
        self.data = old_data()
        lists_v2.migrate(self.data, [])
        self.m = gt.mains_by_key(self.data)
        self.g44 = self.data["platforms"][0]["questions"][0]

    def test_old_keys_are_rejected(self):
        errs = errors_about(old_data())
        self.assertTrue(any("lists_v2" in e for e in errs))

    def test_bad_list_object(self):
        self.g44["list"] = {"key": "collab-list", "items": ["funding-amount"], "mode": "sometimes", "min": 3, "max": 2}
        errs = " | ".join(errors_about(self.data))
        self.assertIn("is no item of 'collab-list'", errs)
        self.assertIn("list mode", errs)
        self.assertIn("min is above max", errs)

    def test_list_key_must_be_a_source(self):
        self.g44["list"]["key"] = "funding-sources"
        self.assertTrue(any("not a MAIN source" in e for e in errors_about(self.data)))

    def test_old_card_title_is_migrated(self):
        card = self.m["collab-list"]["card"]
        del card["name_from"], card["noun"]
        card["title"], card["add_label"] = "Collaborator {n}", "+ Add another collaborator"
        self.assertTrue(any("name_from" in e for e in errors_about(self.data)))
        lists_v2.migrate(self.data, [])
        self.assertEqual((card := self.m["collab-list"]["card"])["add_label"], "Add researcher")
        self.assertEqual(card["name_from"], ["collab-first-name"])
        self.assertEqual(errors_about(self.data), [])

    def test_link_by(self):
        lst = self.m["collab-list"]
        lst["link_by"] = "collab-email"
        self.assertEqual(errors_about(self.data), [])
        lst["link_by"] = "funding-amount"
        self.assertTrue(any("link_by" in e for e in errors_about(self.data)))
        lst["link_by"], lst["link_people"] = "collab-email", False
        self.assertTrue(any("needs link_people" in e for e in errors_about(self.data)))

    def test_card_checks(self):
        self.m["collab-list"]["card"]["questions"].append({"key": "funding-amount", "width": "wide"})
        errs = " | ".join(errors_about(self.data))
        self.assertIn("unknown width", errs)
        self.assertIn("item of both", errs)
        self.m["collab-list"]["card"]["name_from"] = ["org-role"]
        self.assertTrue(any("name_from" in e for e in errors_about(self.data)))
        self.m["org-role"]["card"] = {"questions": []}
        self.assertTrue(any("only goes on a list" in e for e in errors_about(self.data)))


if __name__ == "__main__":
    unittest.main()
