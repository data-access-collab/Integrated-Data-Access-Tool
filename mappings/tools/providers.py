#!/usr/bin/env python3
"""Group the forms by provider and list the platforms (services) each form covers.

    python3 mappings/tools/providers.py [--file ground_truth.json] [--dry-run]

A form entry in "platforms" gets
- "provider": the company (Google, Meta); absent = the form's name,
- "services": the designated platforms the form covers, each {"key", "name", "option"}; absent = the form
  itself. "option" is the service's answer to the form's "service_question",
- "service_question": the form question that picks the service (Google G1): then every selected service
  is its own application on the form. Without it, one application covers all selected services (Meta).
A platform question that applies to some services only lists them in "services" (absent = all; [] = none of
the offered services, e.g. Google's YouTube questions: YouTube has its own form).

Google: Maps, Play, Search, Shopping (G1; YouTube uses its own form, Waze is not designated). YouTube:
provider Google. Meta: Facebook and Instagram, one application. Running it again changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

FORMS = {
    "google": {"provider": "Google", "service_question": "G1", "services": [
        {"key": "google-maps", "name": "Google Maps", "option": "Maps"},
        {"key": "google-play", "name": "Google Play", "option": "Play"},
        {"key": "google-search", "name": "Google Search", "option": "Search"},
        {"key": "google-shopping", "name": "Google Shopping", "option": "Shopping"}]},
    "youtube": {"provider": "Google", "services": [{"key": "youtube", "name": "YouTube", "option": ""}]},
    "meta": {"provider": "Meta", "services": [
        {"key": "facebook", "name": "Facebook", "option": ""},
        {"key": "instagram", "name": "Instagram", "option": ""}]},
}
# Google questions asked for some services only (from the form's conditions on G1; G39–G43 are not structured)
GOOGLE_QUESTIONS = {
    **dict.fromkeys(("G34", "G35", "G36"), ["google-search"]),
    **dict.fromkeys(("G37", "G38"), ["google-maps"]),
    **dict.fromkeys(("G39", "G40", "G41", "G42", "G43"), ["google-play", "google-shopping"]),
    **dict.fromkeys(("G44", "G45", "G46", "G47"), []),  # YouTube: has its own form
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    log = []
    for p in data["platforms"]:
        spec = FORMS.get(p["slug"])
        if not spec or p.get("services"):
            continue
        p.update(spec)
        log.append(f"~ {p['name']}: provider {spec['provider']}, services {', '.join(s['name'] for s in spec['services'])}")
        if p["slug"] == "google":
            for q in p["questions"]:
                if q["key"] in GOOGLE_QUESTIONS:
                    q["services"] = GOOGLE_QUESTIONS[q["key"]]
                    log.append(f"  {q['key']}: {', '.join(q['services']) or 'no offered service'}")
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
