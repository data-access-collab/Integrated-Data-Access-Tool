"""Passages (tools/passages.py) and their validation and export."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import export_idat  # noqa: E402
import gt  # noqa: E402
import passages as P  # noqa: E402

V1 = ("Intro. Researchers must refresh the data every 30 days and delete data that is no longer available. "
      "Other text follows here. Researchers must refresh. End.")


class AnchorTest(unittest.TestCase):
    def setUp(self):
        s = V1.index("Researchers")
        self.p = P.make(V1, s, V1.index("available.") + len("available."), label="Data refresh")

    def test_exact(self):
        a = P.anchor(V1, self.p)
        self.assertEqual((a["status"], V1[a["start"]:a["end"]]), ("ok", self.p["quote"]))

    def test_changed_wording(self):
        a = P.anchor(V1.replace("30 days", "14 days"), self.p)
        self.assertEqual(a["status"], "changed")
        self.assertIn("14 days", a["found"])

    def test_missing(self):
        self.assertEqual(P.anchor("A document about something else entirely, with no such clause.", self.p)["status"], "missing")

    def test_duplicate_quote_told_apart_by_context(self):
        s = V1.rindex("Researchers must refresh.")
        q = P.make(V1, s, s + len("Researchers must refresh"))
        self.assertEqual(P.anchor(V1, q)["start"], s)

    def test_fragment_url(self):
        self.assertEqual(P.fragment_url("https://x.org/t#top", "a-b c"), "https://x.org/t#:~:text=a%2Db%20c")


class CitationTest(unittest.TestCase):
    def data(self):
        return {"categories": [], "main_questions": [], "platforms": [], "flow": [],
                "legal_documents": [{"id": "t", "title": "Terms", "kind": "terms", "status": "found", "url": "https://x.org/t",
                                     "passages": [{"id": "refresh", "quote": "refresh the data", "issue": "data-management",
                                                   "rating": "beyond"}],
                                     "cards": [{"tone": "tip", "body": "b", "passage": "t#refresh"}]}]}

    def test_valid_and_exported(self):
        d = self.data()
        self.assertEqual([e for e in gt.validate(d) if "passage" in e or "legal" in e], [])
        cit = export_idat.help_export(d)["documents"]["t"]["cards"][0]["citation"]
        self.assertEqual((cit["quote"], cit["rating"]), ("refresh the data", "beyond"))
        self.assertIn("#:~:text=refresh%20the%20data", cit["fragment_url"])

    def test_unknown_passage_and_issue(self):
        d = self.data()
        d["legal_documents"][0]["cards"][0]["passage"] = "t#nope"
        d["legal_documents"][0]["passages"][0]["issue"] = "bogus"
        errs = " ".join(gt.validate(d))
        self.assertIn("unknown passage 't#nope'", errs)
        self.assertIn("unknown issue 'bogus'", errs)


class OnPlatformTest(unittest.TestCase):
    def data(self):
        doc = {"id": "t", "title": "Terms", "kind": "terms", "status": "found", "url": "https://x.org/t", "publisher": "acme",
               "passages": [{"id": "refresh", "quote": "refresh the data", "rating": "beyond", "relevant_to": ["retention"]},
                            {"id": "draft", "quote": "draft clause", "suggested": True, "relevant_to": ["retention"]}]}
        law = {"id": "law", "title": "Law", "kind": "law", "status": "found", "url": "https://e.eu/l",
               "passages": [{"id": "art", "quote": "researchers shall", "rating": "within", "relevant_to": ["retention"]}]}
        q = lambda key, res, src: {"key": key, "text": f"{key} text", "category": "legal", "resolution": res, "src": src,
                                   "consents": [{"kind": "agreement", "text": "Accepts the terms", "docs": ["t"],
                                                 "passages": ["t#refresh"]}]}
        return {"categories": [{"key": "legal", "label": "Legal"}],
                "main_questions": [{"key": "retention", "text": "Retention", "category": "legal"},
                                   {"key": "legal-consent", "text": "", "category": "legal"}],
                "platforms": [{"slug": "acme", "name": "Acme", "questions": [q("A1", "mapped", ["legal-consent"])]},
                              {"slug": "other", "name": "Other", "questions": []}],
                "flow": [{"key": "legal", "pages": [{"questions": [{"key": "legal-consent"}, {"key": "retention"}]}]}],
                "legal_documents": [doc, law]}

    def test_migration_is_idempotent_and_leaves_the_flow(self):
        import consent_on_platform as C
        d = self.data()
        self.assertEqual(len(C.migrate(d, "2026-12-03")["changed"]), 1)
        q = d["platforms"][0]["questions"][0]
        self.assertEqual((q["resolution"], q["decided_by"], q["src"]), ("on-platform", "suggestion", ["legal-consent"]))
        self.assertEqual([x["key"] for x in d["flow"][0]["pages"][0]["questions"]], ["retention"])
        q["resolution"] = "mapped"  # set back by hand: stays mapped
        self.assertEqual(C.migrate(d, "2026-12-04")["changed"], [])
        self.assertEqual(q["resolution"], "mapped")

    def test_handover_export(self):
        import consent_on_platform as C
        d = self.data()
        C.migrate(d, "2026-12-03")
        self.assertEqual([e for e in gt.validate(d) if "A1" in e or "passage" in e], [])
        ho = export_idat.legal_export(d)["handover"]
        self.assertEqual((ho[0]["platform"], ho[0]["question"]), ("acme", "A1"))
        item = ho[0]["items"][0]
        self.assertEqual((item["documents"][0]["id"], item["passages"][0]["quote"]), ("t", "refresh the data"))
        self.assertIn("#:~:text=", item["passages"][0]["fragment_url"])

    def test_relevant_passages_by_platform(self):
        rel = export_idat.relevant_passages(self.data())["retention"]
        self.assertEqual([(x["ref"], x["platforms"]) for x in rel], [("t#refresh", ["acme"]), ("law#art", [])])
        # what idat shows for a researcher who selected only "other": the law, not Acme's clause
        shown = [x["ref"] for x in rel if not x["platforms"] or "other" in x["platforms"]]
        self.assertEqual(shown, ["law#art"])


if __name__ == "__main__":
    unittest.main()
