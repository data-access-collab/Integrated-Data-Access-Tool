"""Tests for fetch_legal.py --formwatch against a synthetic formwatch documents directory.

    python3 -m unittest discover -s mappings/tools/tests
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_legal as fl  # noqa: E402


def capture(ddir: Path, cid: str, url: str, text: str, final_url: str | None = None, status: str = "ok") -> None:
    meta = {"id": cid, "url": url, "final_url": final_url or url, "title": cid, "status": status, "detail": "",
            "captured_at": "2026-12-03T01:00:00", "linked_from": [f"x: {cid}"], "last_status": status}
    if status == "ok":
        meta["sha256"] = "x"
        (ddir / f"{cid}.txt").write_text(text + "\n", encoding="utf-8")
    (ddir / f"{cid}.json").write_text(json.dumps(meta), encoding="utf-8")


class FromFormwatch(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.ddir, self.legal, self.live = tmp / "documents", tmp / "legal", tmp / "live"
        for d in (self.ddir, self.legal):
            d.mkdir()
        patches = [mock.patch.object(fl, "LEGAL_DIR", self.legal), mock.patch.object(fl, "LIVE_DIR", self.live),
                   mock.patch.object(fl, "HISTORY", self.legal / "history")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.data = {"legal_documents": [
            {"id": "x-agreement", "title": "X Developer Agreement", "url": "https://docs.x.com/developer-terms/agreement/"},
            {"id": "x-policy", "title": "X Developer Policy", "url": "https://docs.x.com/policy",
             "urls": ["https://developer.x.com/en/developer-terms/policy"]},
            {"id": "old-terms", "title": "Old terms", "url": "https://example.org/old",
             "snapshot": {"source": "formwatch", "sha256": "y", "linked_from": ["x: consent"]}},
        ]}

    def test_matches_by_url_alias_and_redirect(self):
        # trailing slash, ?hl= and a fragment don't matter; the alias and the redirect target both match
        capture(self.ddir, "agreement", "https://www.docs.x.com/developer-terms/agreement?hl=en", "Agreement text")
        capture(self.ddir, "policy", "https://developer.x.com/en/developer-terms/policy", "Policy text")
        capture(self.ddir, "other", "https://t.co/abc", "Redirected text", final_url="https://docs.x.com/policy")
        capture(self.ddir, "unknown", "https://example.org/new-terms", "New terms")
        fl.from_formwatch(self.data, self.ddir, [])
        docs = {d["id"]: d for d in self.data["legal_documents"]}
        self.assertEqual(docs["x-agreement"]["snapshot"]["source"], "formwatch")
        self.assertIn("Agreement text", (self.legal / "x-agreement.txt").read_text())
        self.assertIn(docs["x-policy"]["snapshot"]["formwatch_id"], {"policy", "other"})
        live = json.loads((self.live / "live.json").read_text())["legal"]
        self.assertEqual([c["url"] for c in live["unmatched"]], ["https://example.org/new-terms"])
        self.assertEqual([d["id"] for d in live["no_longer_linked"]], ["old-terms"])
        self.assertIn("example.org/new-terms", (self.live / "legal.md").read_text())

    def test_change_is_reported_only_between_formwatch_copies(self):
        capture(self.ddir, "agreement", "https://docs.x.com/developer-terms/agreement", "Version 1")
        with mock.patch("builtins.print") as out:
            fl.from_formwatch(self.data, self.ddir, [])
        self.assertTrue(any("new" in str(c) for c in out.call_args_list))
        capture(self.ddir, "agreement", "https://docs.x.com/developer-terms/agreement", "Version 2")
        with mock.patch("builtins.print") as out:
            fl.from_formwatch(self.data, self.ddir, [])
        self.assertTrue(any("CHANGED" in str(c) for c in out.call_args_list))

    def test_failed_capture_keeps_the_previous_copy(self):
        self.data["legal_documents"][0]["snapshot"] = {"file": "legal/x-agreement.txt", "sha256": "old"}
        capture(self.ddir, "agreement", "https://docs.x.com/developer-terms/agreement", "", status="login_required")
        fl.from_formwatch(self.data, self.ddir, [])
        self.assertEqual(self.data["legal_documents"][0]["snapshot"]["sha256"], "old")
        live = json.loads((self.live / "live.json").read_text())["legal"]
        self.assertEqual(live["failed"][0]["status"], "login_required")

    def test_a_version_is_kept_only_when_the_text_changes(self):
        for text in ("Version 1", "Version 1", "Version 2"):
            capture(self.ddir, "agreement", "https://docs.x.com/developer-terms/agreement", text)
            with mock.patch("builtins.print"):
                fl.from_formwatch(self.data, self.ddir, [])
        versions = fl.load_history()["x-agreement"]
        self.assertEqual(len(versions), 2)
        self.assertEqual([v["source"] for v in versions], ["formwatch", "formwatch"])
        self.assertIn("Version 2", (fl.HISTORY / versions[-1]["files"]["txt"]).read_text())

    def test_body_of_strips_the_header(self):
        copy = self.legal / "c.txt"
        copy.write_text("Title: T\nURL: https://x\nRetrieved: 2026-12-03\nSHA-256 (text below): ab\n\nThe text.\n\nMore.\n")
        self.assertEqual(fl.body_of(copy), "The text.\n\nMore.")


if __name__ == "__main__":
    unittest.main()
