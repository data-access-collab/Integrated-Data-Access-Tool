#!/usr/bin/env python3
"""Draft idat's platform metadata (Vlopse: operator, platform_type, logo) for every Art. 40(12) form.

    python3 mappings/tools/platform_meta.py [--file ground_truth.json] [--dry-run]

Fills only empty fields and marks the platform "meta_suggested": true until it is checked in the editor
(Platforms page, "Platform in idat"). Also per service of a form (Google, Meta): its own platform_type and logo.

It also fills empty application details from idat's current platform seed
(idat/vlopse/migrations/data/0002_initial_data.json), so exporting the seed loses nothing idat has:
info_url (platform_information), form_url (application_link: a web form or an e-mail address),
account_required and modality. (idat's seed still links Meta to ICPSR's portal; Meta's application now goes
through Facebook's Research Tools Manager, a web form: its form_url and modality "form" are set here.)

The operators are the legal entities of the providers' DSA designations, as far as known on 2026-12-04:
check them against the designation decisions before relying on them. Running it again changes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

# slug -> (operator, platform_type, logo); "" = no logo in Simple Icons (idat shows the first letter)
FORMS = {
    "aliexpress": ("AliExpress Netherlands B.V.", "marketplace", "logo-aliexpress"),
    "apple": ("Apple Distribution International Limited", "app_store", "logo-app-store"),
    "booking": ("Booking.com B.V.", "maps_travel", "logo-booking"),
    "bing": ("Microsoft Ireland Operations Limited", "search_engine", "logo-bing"),
    "google": ("Google Ireland Limited", "search_engine", "logo-google"),
    "linkedin": ("LinkedIn Ireland Unlimited Company", "social_media", "logo-linkedin"),
    "meta": ("Meta Platforms Ireland Limited", "social_media", "logo-meta"),
    "pinterest": ("Pinterest Europe Limited", "social_media", "logo-pinterest"),
    "shein": ("Infinite Styles Services Co. Limited", "marketplace", ""),
    "snap": ("Snap B.V.", "social_media", "logo-snapchat"),
    "tiktok": ("TikTok Technology Limited", "social_media", "logo-tiktok"),
    "temu": ("Whaleco Technology Limited", "marketplace", ""),
    "x": ("Twitter International Unlimited Company", "social_media", "logo-x"),
    "xvideos": ("WebGroup Czech Republic, a.s.", "adult", ""),
    "youtube": ("Google Ireland Limited", "social_media", "logo-youtube"),
}
# service key -> (platform_type, logo)
SERVICES = {
    "google-maps": ("maps_travel", "logo-google-maps"),
    "google-play": ("app_store", "logo-google-play"),
    "google-search": ("search_engine", "logo-google"),
    "google-shopping": ("marketplace", "logo-google"),
    "youtube": ("social_media", "logo-youtube"),
    "facebook": ("social_media", "logo-facebook"),
    "instagram": ("social_media", "logo-instagram"),
}
VLOPSE_SEED = gt.ROOT / "idat" / "vlopse" / "migrations" / "data" / "0002_initial_data.json"


def idat_seed_entry(p: dict, seed: list[dict]) -> dict | None:
    """idat's seed entry of a platform: same name, or the name of its idat fixture (X.com → X)."""
    names = {p["name"].lower(), (p.get("idat_fixture") or "").lower()}
    return next((e for e in seed if e["name"].lower() in names), None)


def from_idat(p: dict, entry: dict, log: list[str]) -> bool:
    changed = False
    for field, theirs in (("info_url", entry.get("platform_information", "")),
                          ("form_url", entry.get("application_link", ""))):
        if not p.get(field) and theirs:
            p[field] = theirs
            log.append(f"  {field} ← idat: {theirs[:70]}")
            changed = True
    if p.get("account_required") is None and "account_required" in entry:
        p["account_required"] = str(entry["account_required"]).lower() == "true"
        log.append(f"  account_required ← idat: {p['account_required']}")
        changed = True
    if not p.get("modality") and entry.get("modality"):
        p["modality"] = entry["modality"]
        log.append(f"  modality ← idat: {p['modality']}")
        changed = True
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    seed = json.loads(VLOPSE_SEED.read_text(encoding="utf-8")) if VLOPSE_SEED.is_file() else []
    log: list[str] = []
    for p in data["platforms"]:
        if p.get("route", "art40-12") != "art40-12":
            continue  # the DSA Data Access Portal is no Vlopse
        before = len(log)
        log.append(f"~ {p['name']}")
        changed = False
        operator, platform_type, logo = FORMS.get(p["slug"], ("", "", ""))
        for field, value in (("operator", operator), ("platform_type", platform_type), ("logo", logo)):
            if value and not p.get(field):
                p[field] = value
                log.append(f"  {field}: {value}")
                changed = True
        for s in p.get("services") or []:
            platform_type, logo = SERVICES.get(s["key"], ("", ""))
            for field, value in (("platform_type", platform_type), ("logo", logo)):
                if value and not s.get(field):
                    s[field] = value
                    log.append(f"  {s['name']}: {field} {value}")
                    changed = True
        entry = idat_seed_entry(p, seed)
        if entry:
            changed = from_idat(p, entry, log) or changed
        if changed:
            p["meta_suggested"] = True
        else:
            del log[before:]
    print("\n".join(log) or "nothing to do")
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if log and not args.dry_run:
        gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
