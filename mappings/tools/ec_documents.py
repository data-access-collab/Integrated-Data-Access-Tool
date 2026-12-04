#!/usr/bin/env python3
"""Index the European Commission's DSA enforcement documents into ground_truth.json ("ec_documents").

    python3 mappings/tools/ec_documents.py                 # read the Commission's page, add new documents
    python3 mappings/tools/ec_documents.py --fetch         # also save copies of documents not saved yet
    python3 mappings/tools/ec_documents.py --fetch --kind decision   # only the decisions (PDFs)
    python3 mappings/tools/ec_documents.py --html page.html          # parse a saved copy of the page

The source is the Commission's overview of designated VLOPs and VLOSEs ("Supervision of the designated very
large online platforms and search engines under DSA"). For every service it lists the enforcement actions
(designation, requests for information, opening of proceedings, preliminary findings, commitments, fines …),
each dated and linked to a decision PDF and/or a press release. Every linked document becomes one entry, with
its date, action, the services it concerns and their mapper slugs. One press release can concern several
services (the 2023 designations): it is one entry with all of them.

A later run reports the documents the page added (the Commission published something) and the ones it no
longer lists. Entries keep their id, so help tips and cards can cite one ("doc": "<id>").

--fetch saves a copy to mappings/legal/ec/<id>.txt (and the PDF for decisions), with the same header as
fetch_legal.py, and records it in the entry's "snapshot". Commission documents don't change once published,
so only entries without a copy are fetched (--refetch for all). formwatch's info page "ec_vlops" watches the
page every day; this script turns what it shows into entries.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import fetch_legal
import gt

PAGE_URL = "https://digital-strategy.ec.europa.eu/en/policies/list-designated-vlops-and-vloses"
EC_DIR = gt.ROOT / "mappings" / "legal" / "ec"
PUBLISHER = "European Commission"

# The Commission's service names → the mapper's platform slugs (services the mapper has no form for: none).
SERVICE_SLUGS = {
    "aliexpress": "aliexpress", "app store": "apple", "bing": "bing", "booking.com": "booking",
    "facebook": "meta", "instagram": "meta", "google maps": "google", "google play": "google",
    "google search": "google", "google shopping": "google", "youtube": "youtube", "linkedin": "linkedin",
    "pinterest": "pinterest", "shein": "shein", "snapchat": "snap", "temu": "temu", "tiktok": "tiktok",
    "x": "x", "xnxx": "xvideos", "xvideos": "xvideos",
}
# The action in front of the links → a short type, first match wins.
ACTIONS = [
    ("fine", r"\bfines?\b"), ("commitments", r"commitment"), ("action-plan", r"action plan"),
    ("termination", r"terminat|ending .*designation"), ("designation", r"designat"),
    ("preliminary-findings", r"preliminar"), ("retention-order", r"retention order"),
    ("proceedings", r"opening of proceedings|opens|investigat"), ("request-for-information", r"request.* information|\brfi\b"),
    ("statement", r"statement"),
]


def document_kind(link_text: str, url: str) -> str:
    t = link_text.lower()
    if "summary" in t or "eur-lex" in url:
        return "summary"
    if "annex" in t:
        return "annex"
    if "commitment" in t and "press" not in t:
        return "commitments"
    if "monitoring trustee" in t:
        return "other"
    if "decision" in t or "/redirection/document/" in url:
        return "decision"
    if "statement" in t:
        return "statement"
    return "press-release"


def action_type(action: str) -> str:
    return next((k for k, r in ACTIONS if re.search(r, action, re.I)), "other")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse(page: str) -> tuple[list[dict], str]:
    """[{date, action, service, link_text, url}] for every link in every service's enforcement list,
    and the page's "Information updated on …" date."""
    updated = re.search(r"Information updated on ([^.<]+)", page)
    blocks = re.split(r'<h2 id="ecl-inpage-[^"]*">', page)[1:]
    items = []
    for b in blocks:
        service = text_of(b.split("</h2>", 1)[0])
        if not service or service.lower().startswith("notes"):
            continue
        actions = b.split("DSA enforcement actions", 1)
        if len(actions) < 2:
            continue
        ul = re.search(r"<ul>(.*?)</ul>", actions[1], re.S)
        for li in re.findall(r"<li>(.*?)</li>", ul.group(1) if ul else "", re.S):
            m = re.match(r"\s*(\d{2})\.(\d{2})\.(\d{4})\s*:\s*", text_of(li))
            if not m:
                continue
            date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
            action = re.sub(r"\s*\(.*$", "", text_of(li)[m.end():]).strip()
            for href, label in re.findall(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', li, re.S):
                url = html.unescape(href)
                if url.startswith("//"):
                    url = "https:" + url
                items.append({"date": date, "action": action, "service": service,
                              "link_text": text_of(label).rstrip(")").strip(), "url": url})
    return items, (updated.group(1).strip() if updated else "")


def entries(items: list[dict]) -> dict[str, dict]:
    """One entry per document URL; a document linked from several services lists them all."""
    out: dict[str, dict] = {}
    for it in items:
        e = out.get(it["url"])
        if e is None:
            kind = document_kind(it["link_text"], it["url"])
            out[it["url"]] = e = {"date": it["date"], "action": it["action"], "action_type": action_type(it["action"]),
                                  "kind": kind, "url": it["url"], "services": [], "link_text": it["link_text"]}
        elif it["date"] < e["date"]:
            e["date"] = it["date"]  # the AliExpress press release is listed under two dates
        if it["service"] not in e["services"]:
            e["services"].append(it["service"])
    for e in out.values():
        e["platforms"] = sorted({SERVICE_SLUGS[s.lower()] for s in e["services"] if s.lower() in SERVICE_SLUGS})
    return out


def title_of(e: dict) -> str:
    who = e["services"][0] if len(e["services"]) == 1 else (
        ", ".join(e["services"]) if len(e["services"]) <= 3 else f"{len(e['services'])} services")
    kind = {"decision": "Commission decision", "press-release": "Press release", "summary": "Decision summary",
            "annex": "Annex to the decision", "commitments": "Commitments", "statement": "Statement"}.get(e["kind"], e["link_text"])
    return f"{who}: {e['action']} – {kind}"


def new_id(e: dict, taken: set[str]) -> str:
    who = slugify(e["services"][0]) if len(e["services"]) == 1 else (
        "meta" if set(e["services"]) <= {"Facebook", "Instagram"} else "multi")
    base = f"ec-{e['date']}-{who}-{e['action_type']}-{e['kind']}"
    i, n = base, 2
    while i in taken:
        i, n = f"{base}-{n}", n + 1
    return i


def presscorner(url: str) -> tuple[str, str] | None:
    """The press corner renders its pages with JavaScript; its JSON API has the text. (title, text) or None."""
    m = re.search(r"presscorner/detail/(\w+)/(\w+?)_(\d+)_(\d+)", url)
    if not m:
        return None
    lang, typ, yy, num = m.groups()
    api = (f"https://ec.europa.eu/commission/presscorner/api/documents?reference={typ.upper()}/{yy}/{num}"
           f"&language={lang}")
    req = urllib.request.Request(api, headers={"User-Agent": fetch_legal.USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode("utf-8")).get("docuLanguageResource") or {}
    parser = fetch_legal.TextExtractor()
    parser.feed(f"<h1>{res.get('title', '')}</h1><p>{res.get('subtitle', '')}</p>{res.get('htmlContent', '')}")
    return (res.get("title") or "").strip(), parser.text()


def fetch_copy(doc: dict, today: str) -> str:
    """Save legal/ec/<id>.txt (and .pdf for PDFs). Returns a status line."""
    EC_DIR.mkdir(parents=True, exist_ok=True)
    pc = presscorner(doc["url"])
    if pc and len(pc[1]) >= 500:
        return save_text(doc, today, pc[0], pc[1], doc["url"] + " (press corner API)", None)
    req = urllib.request.Request(doc["url"], headers={"User-Agent": fetch_legal.USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body, ctype, final = resp.read(), resp.headers.get("Content-Type", ""), resp.geturl()
    pdf = None
    if "pdf" in ctype or body[:5] == b"%PDF-":
        pdf = EC_DIR / f"{doc['id']}.pdf"
        pdf.write_bytes(body)
        if not shutil.which("pdftotext"):
            return "PDF saved, no text (install poppler-utils for pdftotext)"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "t.txt"
            subprocess.run(["pdftotext", "-layout", str(pdf), str(out)], check=True)
            text = out.read_text(encoding="utf-8", errors="replace").strip()
        title = ""
    else:
        parser = fetch_legal.TextExtractor()
        parser.feed(body.decode(resp.headers.get_content_charset() or "utf-8", errors="replace"))
        title, text = parser.title.strip(), parser.text()
        if len(text) < 500:
            return f"only {len(text)} characters (JavaScript page?): not saved"
    return save_text(doc, today, title, text, final, pdf)


def save_text(doc: dict, today: str, title: str, text: str, final: str, pdf: Path | None) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    header = (f"Title: {doc['title']}\nPage title: {title}\nURL: {doc['url']}\n"
              f"{'Final URL: ' + final + chr(10) if final != doc['url'] else ''}Retrieved: {today}\n"
              f"SHA-256 (text below): {digest}\n\n")
    (EC_DIR / f"{doc['id']}.txt").write_text(header + text + "\n", encoding="utf-8")
    doc["snapshot"] = {"file": f"legal/ec/{doc['id']}.txt", "retrieved": today, "sha256": digest, "chars": len(text)}
    if pdf:
        doc["snapshot"]["pdf"] = f"legal/ec/{doc['id']}.pdf"
    return f"{len(text)} characters{' (PDF)' if pdf else ''}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--html", type=Path, help="parse this saved copy of the page instead of downloading it")
    ap.add_argument("--fetch", action="store_true", help="save copies of the documents that have none yet")
    ap.add_argument("--refetch", action="store_true", help="save copies of all documents again")
    ap.add_argument("--kind", action="append", help="with --fetch: only these kinds (decision, press-release …)")
    ap.add_argument("ids", nargs="*", help="with --fetch: only these ids")
    args = ap.parse_args()

    if args.html:
        page = args.html.read_text(encoding="utf-8")
    else:
        req = urllib.request.Request(PAGE_URL, headers={"User-Agent": fetch_legal.USER_AGENT, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            page = resp.read().decode("utf-8", errors="replace")
    items, updated = parse(page)
    if len(items) < 50:
        print(f"only {len(items)} links found: has the page's layout changed? Nothing written.")
        return 1
    found = entries(items)
    data = gt.load(args.file)
    docs = data.setdefault("ec_documents", [])
    by_url = {d["url"]: d for d in docs}
    taken = {d["id"] for d in docs}
    today = time.strftime("%Y-%m-%d")
    added, changed = [], []
    for url, e in sorted(found.items(), key=lambda kv: (kv[1]["date"], kv[0])):
        d = by_url.get(url)
        fields = {"title": title_of(e), "kind": e["kind"], "date": e["date"], "action": e["action"],
                  "action_type": e["action_type"], "services": e["services"], "platforms": e["platforms"]}
        if d is None:
            d = {"id": new_id(e, taken), "publisher": PUBLISHER, **fields, "url": url, "status": "listed",
                 "first_seen": today}
            taken.add(d["id"])
            docs.append(d)
            added.append(d)
        else:
            if any(d.get(k) != v for k, v in fields.items() if k != "title"):
                changed.append(d["id"])
            d.update({k: v for k, v in fields.items() if k != "title" or not d.get("title_edited")})
            d["status"] = "listed"
        d["checked"] = today
    gone = [d for d in docs if d["url"] not in found and d.get("status") == "listed"]
    for d in gone:
        d["status"] = "no-longer-listed"
    docs.sort(key=lambda d: (d["date"], d["id"]))
    data["ec_source"] = {"url": PAGE_URL, "updated": updated, "checked": today, "links": len(items),
                         "documents": len(found)}

    print(f"Commission page updated on {updated or '?'}: {len(items)} links, {len(found)} documents")
    for d in added:
        print(f"+  {d['date']} {d['id']}: {d['action']} ({', '.join(d['services'])})")
    for i in changed:
        print(f"~  {i}: date, action or services changed")
    for d in gone:
        print(f"-  {d['id']}: no longer listed")

    if args.fetch or args.refetch:
        for d in docs:
            if args.ids and d["id"] not in args.ids:
                continue
            if args.kind and d["kind"] not in args.kind:
                continue
            if d.get("snapshot") and not args.refetch:
                continue
            try:
                print(f"   {d['id']}: {fetch_copy(d, today)}")
            except (urllib.error.URLError, TimeoutError, OSError, subprocess.CalledProcessError) as e:
                print(f"!  {d['id']}: {e}")
            time.sleep(0.5)  # be gentle with the Commission's servers

    errors = gt.validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    gt.dump(data, args.file)
    print(f"\n{len(added)} new, {len(changed)} changed, {len(gone)} no longer listed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
