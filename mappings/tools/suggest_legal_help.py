#!/usr/bin/env python3
"""Suggest passages and help cards on the legal documents from legal-analysis.md.

    python3 mappings/tools/suggest_legal_help.py            # add suggestions to ground_truth.json
    python3 mappings/tools/suggest_legal_help.py --dry-run  # only report

From section 4 (one table per issue: platform, clause, rating) it creates a **passage** wherever a phrase the
analysis quotes ("…", at least four words) is found verbatim in one of that platform's documents (mappings/legal/
<id>.txt). The passage gets the issue, the rating and the analysis's wording as its note. Every clause rated
"beyond" also becomes a **pitfall card** on that document, citing the passage when one was found; the cards without
one are listed, so a clause can be highlighted by hand (editor: Legal → document → Text).

From section 1 (a box per platform: who signs, main constraints, what to ask for, the Commission's findings) it
drafts cards on the platform's main research terms.

Everything is marked as a suggestion ("suggested": true) for review in the editor, and carries an "origin"
(e.g. "legal-analysis.md §4.8 TikTok"): a second run adds nothing that is already there. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path

import fetch_legal
import gt
import passages as P

ANALYSIS = gt.ROOT / "mappings" / "legal-analysis.md"
# §4.n → passages.ISSUES key
SECTION_ISSUE = {1: "qualification", 2: "access", 3: "use", 4: "monitoring", 5: "rates", 6: "scraping", 7: "sharing",
                 8: "data-management", 9: "procedural", 10: "publication", 11: "liability", 12: "changes",
                 13: "governing-law", 14: "costs"}
# §1 boxes → the platform's main research terms (the document a researcher agrees to)
MAIN_TERMS = {"tiktok": "tiktok-research-terms", "youtube": "youtube-researcher-terms", "x": "x-developer-agreement",
              "google": "google-researcher-aup", "meta": "meta-research-tools-terms",
              "linkedin": "linkedin-research-terms", "aliexpress": "aliexpress-researcher-terms"}
BOX_TONE = {"main constraints": "pitfall", "ask for": "tip", "commission": "tip"}  # else: requirement
QUOTE = re.compile(r"[\"“]([^\"”]{12,400})[\"”]")


def platform_slug(name: str) -> str:
    n = name.strip().lower()
    return {"x.com": "x", "booking.com": "booking"}.get(n, n.split(" (")[0].split(",")[0].strip())


def plain(md: str) -> str:
    return re.sub(r"\*\*|__", "", md).strip()


def section4(text: str) -> list[dict]:
    """Rows of the per-issue tables: {section, issue, platform, clause, rating}."""
    rows, sec = [], None
    for line in text.splitlines():
        m = re.match(r"^### 4\.(\d+)\s", line)
        if m:
            sec = int(m.group(1))
            continue
        if line.startswith("## ") and not line.startswith("## 4"):
            sec = None
        if sec and line.startswith("|") and not re.match(r"^\|\s*(-|Platform)", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3:
                rating = re.search(r"\b(within|beyond|unclear)\b", cells[2])
                rows.append({"section": sec, "issue": SECTION_ISSUE.get(sec, ""), "platform": platform_slug(cells[0]),
                             "clause": cells[1], "rating": rating.group(1) if rating else "", "rating_text": plain(cells[2])})
    return rows


def section1(text: str) -> dict[str, list[tuple[str, str]]]:
    """{platform: [(label, body markdown)]}: the top-level bullets of each box, with their sub-bullets."""
    m = re.search(r"^## 1\..*?$(.*?)^## 2\.", text, re.S | re.M)
    boxes: dict[str, list[tuple[str, str]]] = {}
    if not m:
        return boxes
    for part in re.split(r"^### ", m.group(1), flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        plat = platform_slug(head)
        items, cur = [], None
        for line in body.splitlines():
            b = re.match(r"^- \*\*(.+?):\*\*\s*(.*)$", line)
            if b:
                cur = [b.group(1), b.group(2)]
                items.append(cur)
            elif cur and re.match(r"^\s+- ", line):
                cur[1] += "\n- " + line.strip()[2:]
        boxes[plat] = [(label, body.strip()) for label, body in items]
    return boxes


class Corpus:
    """The current text copies of the legal documents, searchable with runs of whitespace collapsed."""

    def __init__(self, data: dict):
        self.docs: dict[str, tuple[str, str, list[int]]] = {}
        for d in data.get("legal_documents", []):
            f = (d.get("snapshot") or {}).get("file")
            path = gt.ROOT / "mappings" / f if f else None
            if not path or not path.exists():
                continue
            text = fetch_legal.body_of(path)
            flat, idx = [], []
            last_space = True
            for i, ch in enumerate(text):
                sp = ch.isspace()
                if sp and last_space:
                    continue
                flat.append(" " if sp else ch)
                idx.append(i)
                last_space = sp
            self.docs[d["id"]] = (text, "".join(flat), idx)

    def find(self, doc_ids: list[str], phrase: str) -> tuple[str, int, int] | None:
        q = re.sub(r"\s+", " ", phrase).strip()
        for did in doc_ids:
            if did not in self.docs:
                continue
            text, flat, idx = self.docs[did]
            at = flat.find(q)
            if at >= 0:
                return did, idx[at], idx[at + len(q) - 1] + 1
        return None


def passage_label(clause: str, phrase: str) -> str:
    """The analysis's bold phrase when it contains the quote's start, else the quote's first words."""
    words = phrase.split()
    for bold in re.findall(r"\*\*(.+?)\*\*", clause):
        if phrase[:20].lower() in bold.lower() or bold.lower() in phrase.lower():
            return plain(bold)[:80]
    return " ".join(words[:8]) + ("…" if len(words) > 8 else "")


def card(tone: str, body: str, platform: str, origin: str, passage: str = "") -> dict:
    c = {"tone": tone, "platform": platform, "body": body, "footer": f"Source: {origin.replace('legal-analysis.md', 'idat legal analysis')}",
         "url": "", "suggested": True, "origin": origin}
    if passage:
        c["passage"] = passage
    return c


def suggest(data: dict) -> dict:
    text = ANALYSIS.read_text(encoding="utf-8")
    corpus = Corpus(data)
    docs = {d["id"]: d for d in data.get("legal_documents", [])}
    slugs = {p["slug"] for p in data.get("platforms", [])}
    by_publisher: dict[str, list[str]] = {}
    for d in data.get("legal_documents", []):
        if d.get("kind") not in ("law", "reference"):
            by_publisher.setdefault((d.get("publisher") or "").lower(), []).append(d["id"])
    report = {"passages": [], "cards": [], "uncited": [], "skipped": 0}
    today = time.strftime("%Y-%m-%d")

    def has_origin(doc: dict, origin: str) -> bool:
        return any(x.get("origin") == origin for x in [*doc.get("cards", []), *doc.get("passages", [])])

    for row in section4(text):
        cands = [MAIN_TERMS.get(row["platform"], "")] + by_publisher.get(row["platform"], [])
        cands = list(dict.fromkeys(c for c in cands if c in docs))
        if not cands:
            continue
        origin = f"legal-analysis.md §4.{row['section']} {row['platform']}"
        cited = ""
        for phrase in QUOTE.findall(row["clause"]):
            if len(phrase.split()) < 4:
                continue
            hit = corpus.find(cands, phrase)
            if not hit:
                continue
            did, s, e = hit
            doc = docs[did]
            o = f"{origin}: {phrase[:60]}"
            existing = next((p for p in doc.get("passages", []) if p.get("origin") == o), None)
            if existing:
                if existing.get("suggested") and existing.get("label") in P.ISSUES.values():
                    existing["label"] = passage_label(row["clause"], phrase)  # the generic label of an earlier run
                cited = cited or f"{did}#{existing['id']}"
                report["skipped"] += 1
                continue
            ctext = corpus.docs[did][0]
            label = passage_label(row["clause"], phrase)
            p = P.make(ctext, s, e, label=plain(label)[:80], taken={x["id"] for x in doc.get("passages", [])},
                       note=f"Analysis: {plain(row['clause'])} Rating: {row['rating_text']}"[:1200],
                       issue=row["issue"], rating=row["rating"], relevant_to=[],
                       sha256=hashlib.sha256(ctext.encode("utf-8")).hexdigest(), created=today,
                       suggested=True, origin=o)
            doc.setdefault("passages", []).append(p)
            report["passages"].append(f"{did}#{p['id']} ({row['issue']}, {row['rating'] or '?'})")
            cited = cited or f"{did}#{p['id']}"
        if row["rating"] != "beyond":
            continue
        target = docs[cited.split("#")[0]] if cited else docs[cands[0]]
        if has_origin(target, origin):
            report["skipped"] += 1
            continue
        body = f"**{P.ISSUES.get(row['issue'], row['issue'])}:** {plain(row['clause'])}"
        target.setdefault("cards", []).append(card("pitfall", body, row["platform"] if row["platform"] in slugs else "",
                                                   origin, cited))
        report["cards"].append(f"{target['id']}: {origin}")
        if not cited:
            report["uncited"].append(f"{target['id']}: {origin} — {plain(row['clause'])[:100]}")

    for plat, items in section1(text).items():
        did = MAIN_TERMS.get(plat)
        if did not in docs:
            continue
        for label, body in items:
            origin = f"legal-analysis.md §1 {plat}: {label}"
            if has_origin(docs[did], origin):
                report["skipped"] += 1
                continue
            tone = BOX_TONE.get(label.lower(), "requirement")
            docs[did].setdefault("cards", []).append(card(tone, f"**{label}:** {body}", plat if plat in slugs else "", origin))
            report["cards"].append(f"{did}: {origin}")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    rep = suggest(data)
    print(f"passages: {len(rep['passages'])} new")
    for x in rep["passages"]:
        print(f"  + {x}")
    print(f"cards: {len(rep['cards'])} new ({rep['skipped']} already there)")
    if rep["uncited"]:
        print(f"\n{len(rep['uncited'])} cards rest on a clause whose quote wasn't found verbatim: highlight it by hand")
        for x in rep["uncited"]:
            print(f"  ? {x}")
    if args.dry_run:
        return 0
    errors = gt.validate(data)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    gt.dump(data, args.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
