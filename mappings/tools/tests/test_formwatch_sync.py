"""Tests for formwatch_sync.py against a small synthetic formwatch snapshot.

    python3 -m unittest discover -s mappings/tools/tests
"""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import formwatch_sync as fs  # noqa: E402


def q(key, text, input_type, required, options=(), cond="", constraints=None, suggested=False, **extra):
    out = {"key": key, "text": text, "input_type": input_type, "type_raw": "", "required": required,
           "options": list(options), "details": "", "condition_raw": cond, "conditions": [], "resolution": "open",
           "src": [], "operation": None, "note": "", **extra}
    if constraints is not None:
        out["constraints"], out["constraints_suggested"] = constraints, suggested
    return out


def field(question, type_, required=False, options=(), maxlength=None, shown_when=()):
    return {"question": question, "type": type_, "required": required, "maxlength": maxlength,
            "options": list(options), "page": 1, "shown_when": [list(p) for p in shown_when], "hidden_when": []}


def platform():
    return {"slug": "mock", "name": "Mock", "questions": [
        q("MO1", "Your full legal name", "text", True, constraints={"max_chars": 100}),
        q("MO2", "Select the platform", "selection", True, ["Maps", "Play"]),
        q("MO3", "Proposal", "text", True, constraints={"max_chars": 5000, "note": "max 5000 chars"}, suggested=True),
        q("MO4", "Phone number of your mother", "text", False),
    ]}


SNAP = {"platform": "mock", "mapper_slug": "mock", "kind": "form", "url": "http://x", "status": "ok",
        "captured_at": "2026-12-02T10:00:00", "warnings": [], "fields": {
            "your-full-legal-name#text": field("Your Full Legal Name", "text", True, maxlength=200),
            "select-the-platform#choice": field("Select the platform:", "single-select", True, ["Maps", "Play", "Search"]),
            "research-proposal#textarea": field("Research proposal", "textarea", True, maxlength=3000),
            "static-ip#text": field("Static IP address", "text", shown_when=[["Select the platform: = Play"]]),
        }}


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.p = platform()
        self.matches = fs.match(self.p, SNAP["fields"])

    def test_match_one_to_one_with_rewording(self):
        self.assertEqual({k: v[0] for k, v in self.matches.items()}, {
            "MO1": "your-full-legal-name#text", "MO2": "select-the-platform#choice",
            "MO3": "research-proposal#textarea"})

    def test_drift(self):
        kinds = {(i["kind"], i["key"]) for i in fs.drift(self.p, SNAP, self.matches)}
        self.assertIn(("text", "MO3"), kinds)
        self.assertIn(("options", "MO2"), kinds)
        self.assertIn(("limit", "MO1"), kinds)
        self.assertIn(("missing", "MO4"), kinds)
        self.assertIn(("new", None), kinds)
        self.assertNotIn(("text", "MO1"), kinds)  # case only
        self.assertNotIn(("text", "MO2"), kinds)  # punctuation only

    def test_link_then_rerun_is_stable(self):
        log = []
        fs.link(self.p, self.matches, log)
        self.assertTrue(self.p["questions"][0]["live_key_suggested"])
        again = fs.match(self.p, SNAP["fields"])
        log2 = []
        fs.link(self.p, again, log2)
        self.assertEqual(log2, [])
        self.assertFalse(any(i["kind"] == "match" for i in fs.drift(self.p, SNAP, again)))

    def test_apply_limits_keeps_decided(self):
        log = []
        fs.apply_limits(self.p, SNAP["fields"], self.matches, "2026-12-02", log)
        mo1, _, mo3, _ = self.p["questions"]
        self.assertEqual(mo1["constraints"], {"max_chars": 100})  # decided in the editor
        self.assertEqual(mo3["constraints"]["max_chars"], 3000)
        self.assertEqual(mo3["constraints"]["note"], "max 5000 chars; live form 2026-12-02: maxlength 3000")
        fs.apply_limits(self.p, SNAP["fields"], self.matches, "2026-12-02", log)
        self.assertEqual(len(log), 1)

    def test_review_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mock-questions.csv"
            fs.review_csv(path, self.p, SNAP, self.matches, "2026-12-02")
            with path.open(encoding="utf-8") as fh:
                rows = {r["Key"]: r for r in csv.DictReader(fh)}
        self.assertEqual(list(rows), ["MO1", "MO2", "MO3", "MO3a", "MO4"])
        self.assertEqual(rows["MO1"]["Question"], "Your full legal name")  # unchanged question stays
        self.assertEqual(rows["MO2"]["Options"], "Maps | Play | Search")
        self.assertEqual(rows["MO3"]["Question"], "Research proposal")
        self.assertEqual(rows["MO3a"]["Resolution"], "unmapped")
        self.assertEqual(rows["MO3a"]["Form condition"], "if Select the platform: = Play")
        self.assertTrue(rows["MO4"]["Note"].startswith("CHECK:"))
        self.assertEqual(self.p["questions"][2]["text"], "Proposal")  # the original is untouched


if __name__ == "__main__":
    unittest.main()
