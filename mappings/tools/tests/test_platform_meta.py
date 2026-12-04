"""Tests for idat's platform metadata: validation, tools/platform_meta.py and the seed/vlopses.json export.

    python3 -m unittest discover -s mappings/tools/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import export_idat  # noqa: E402
import gt  # noqa: E402
import platform_meta  # noqa: E402

IDAT_SEED = [
    {"name": "X", "account_required": "False", "application_link": "https://x.example/form", "modality": "form"},
    {"name": "Meta", "account_required": "True", "modality": "form",
     "application_link": "https://icpsr.atlassian.net/servicedesk", "platform_information": "https://meta.example"},
    {"name": "MySpace", "account_required": "False", "modality": "form"},
]


def platform(slug: str, name: str, **kw) -> dict:
    return {"slug": slug, "name": name, "route": "art40-12", "questions": [], **kw}


class ValidationTests(unittest.TestCase):
    def errors(self, **kw) -> list[str]:
        errors: list[str] = []
        gt.validate_platform_meta({"platforms": [platform("x", "X.com", **kw)]}, errors)
        return errors

    def test_known_values_pass(self):
        self.assertEqual(self.errors(platform_type="social_media", logo="logo-x", modality="icpsr"), [])

    def test_unknown_values_fail(self):
        errors = self.errors(platform_type="video", logo="logo-nope", modality="fax")
        self.assertEqual(len(errors), 3)

    def test_service_values_are_checked(self):
        errors: list[str] = []
        p = platform("google", "Google", services=[{"key": "google-maps", "name": "Maps", "platform_type": "maps"}])
        gt.validate_platform_meta({"platforms": [p]}, errors)
        self.assertIn("Google › Maps", errors[0])


class FromIdatTests(unittest.TestCase):
    def test_fills_only_empty_fields_and_finds_the_fixture_name(self):
        p = platform("x", "X.com", idat_fixture="x", form_url="https://mine.example", account_required=None, modality="")
        entry = platform_meta.idat_seed_entry(p, IDAT_SEED)
        self.assertEqual(entry["name"], "X")
        self.assertTrue(platform_meta.from_idat(p, entry, []))
        self.assertEqual(p["form_url"], "https://mine.example")
        self.assertIs(p["account_required"], False)
        self.assertEqual(p["modality"], "form")

    def test_modality_is_taken_as_idat_has_it(self):
        p = platform("meta", "Meta", modality="")
        platform_meta.from_idat(p, IDAT_SEED[1], [])
        self.assertEqual(p["modality"], "form")


class VlopseSeedTests(unittest.TestCase):
    def seed(self, *platforms) -> tuple[list[dict], list[str], list[str]]:
        warn: list[str] = []
        with mock.patch.object(Path, "read_text", return_value=__import__("json").dumps(IDAT_SEED)), \
                mock.patch.object(Path, "is_file", return_value=True):
            seed, lines = export_idat.vlopse_seed({"platforms": list(platforms)}, warn)
        return seed, lines, warn

    def test_idat_format_with_the_new_fields(self):
        [entry], _, _ = self.seed(platform("x", "X.com", idat_fixture="x", operator="X Corp", platform_type="social_media",
                                           logo="logo-x", form_url="https://x.example/form", account_required=False,
                                           modality="form"))
        self.assertEqual(entry, {"name": "X", "operator": "X Corp", "platform_type": "social_media", "logo": "logo-x",
                                 "platform_information": "", "account_required": "False",
                                 "application_link": "https://x.example/form", "modality": "form"})

    def test_defaults_and_report(self):
        portal = {**platform("dsa-access-portal", "Portal"), "route": "art40-4"}
        seed, lines, _ = self.seed(platform("temu", "Temu"), portal)
        self.assertEqual([(e["name"], e["platform_type"], e["modality"]) for e in seed], [("Temu", "other", "unknown")])
        self.assertIn("- Temu: new in idat", lines)
        self.assertTrue(any(line.startswith("- MySpace: only in idat") for line in lines))

    def test_changes_and_inconsistent_links_are_reported(self):
        meta = platform("meta", "Meta", modality="icpsr", account_required=True,
                        form_url="https://www.facebook.com/research-tools-manager",
                        info_url="https://meta.example", meta_suggested=True)
        _, lines, warn = self.seed(meta)
        self.assertIn("application_link", lines[0])
        self.assertIn("modality 'form' → 'icpsr'", lines[0])
        self.assertTrue(any("not ICPSR's portal" in w for w in warn))
        self.assertTrue(any("suggestions" in w for w in warn))


if __name__ == "__main__":
    unittest.main()
