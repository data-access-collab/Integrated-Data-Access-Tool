#!/usr/bin/env python3
"""Add the first drafts of help texts to ground_truth.json, marked as suggestions.

    python3 mappings/tools/draft_help.py [--file ground_truth.json] [--dry-run]

Drafted on 2026-12-01 for Art. 40(12) applications from: the DSA (Art. 34, 40), the
Delegated Act on data access (Art. 8, 9; it governs Art. 40(4), and is cited where
platforms ask the same for 40(12)), Weizenbaum Policy Paper 14 (2025), the
Tech Policy Press article on the X decision (2026-02-12) and the DSA 40 Collaboratory
FAQ. Texts are paraphrased; every tip and card names its source.

Every item gets "suggested": true, so it shows under Issues until accepted or edited in
the editor. Items are matched by id (tips) or body (cards): running it again adds
nothing twice and never touches edited or accepted items.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

DSA = ("DSA", "https://eur-lex.europa.eu/eli/reg/2022/2065/oj")
DA = ("Delegated Act on data access", "")
PP14 = ("Weizenbaum Policy Paper 14 (2025)", "https://dsa40collaboratory.eu/publications/")
XFINE = ("Tech Policy Press: What the X fine reveals about Art. 40 (2026)",
         "https://www.techpolicy.press/what-the-x-fine-reveals-about-data-access-under-article-40-of-the-digital-services-act/")
FAQ = ("DSA 40 Collaboratory FAQ", "https://dsa40collaboratory.eu/faq/")


def card(tone: str, body: str, src: tuple[str, str], where: str = "") -> dict:
    footer = f"Source: {where or src[0]}"
    return {"tone": tone, "platform": "", "body": body, "footer": footer, "url": src[1], "suggested": True}


def tip(id_: str, title: str, body: str, src: tuple[str, str], where: str = "") -> dict:
    return {"id": id_, "title": title, "body": body, "source": where or src[0], "url": src[1], "suggested": True}


REQ_40_12 = card("requirement", "Data from Art. 40(12) access may be used solely for research that contributes to the detection, "
                 "identification and understanding of systemic risks in the EU (Art. 34(1)).", DSA, "Art. 40(12) DSA")
REQ_NECPROP = card("requirement", "Show that the data and the time frames you request are necessary for, and proportionate to, "
                   "the purpose of your research. Art. 40(12) applies this condition of Art. 40(8)(e).", DSA, "Art. 40(8)(e), 40(12) DSA")
REQ_SECURITY = card("requirement", "You must be able to meet the data security and confidentiality requirements of the request and "
                    "protect personal data, and describe the technical and organisational measures you have in place. Art. 40(12) "
                    "applies this condition of Art. 40(8)(d).", DSA, "Art. 40(8)(d), 40(12) DSA")
REQ_INDEP = card("requirement", "You must be independent from commercial interests (Art. 40(8)(b)), and your application must "
                 "disclose the funding of the research (Art. 40(8)(c)). Both apply to Art. 40(12).", DSA, "Art. 40(8)(b)–(c), 40(12) DSA")
TIP_NOT_AFFIL = card("tip", "Art. 40(12) does not require affiliation with a research organisation: the Commission found that "
                     "refusing access only because of a researcher's (non-)affiliation breaches it. Platforms may still ask about it.", XFINE)
TIP_SCOPE = card("tip", "Name the risk, the feature or use of the service you study, and the people or region in the EU concerned.", DSA,
                 "Art. 34(1)–(2) DSA")

GROUPS = {
    "research_project": {
        "cards": [REQ_40_12,
                  card("tip", "Systemic risk is read broadly: research on how a service is used (not only its design), comparative "
                       "studies beyond the EU, and qualitative or small-n studies can all contribute if they help understand risks in the EU.", XFINE)],
        "tips": [tip("based-outside-eu", "Do I have to be based in the EU?",
                     "No. Art. 40(12) limits what the research is about (systemic risks in the EU), not where researchers are based. "
                     "The Commission found that X breached Art. 40(12) by rejecting researchers outside the EU.", XFINE)],
    },
    "requested_data": {
        "cards": [REQ_NECPROP,
                  card("pitfall", "Researchers report long back-and-forths in which platforms ask them to narrow the purpose and the data "
                       "step by step. A precise description of each data type and why you need it helps avoid this.", PP14),
                  card("tip", "Describe the format and scope of the data and, where possible, the specific attributes, metadata and "
                       "documentation you need.", DA, "Delegated Act on data access, Art. 8(c) (Art. 40(4)); platforms ask the same")],
    },
    "data_security": {
        "cards": [REQ_SECURITY,
                  card("tip", "Cover network security, encryption, access control, backups, data integrity, incident response, the "
                       "storage period and deletion plan, who may access the data, and training on data protection.", DA,
                       "Delegated Act on data access, Art. 9(4) (Art. 40(4)); a useful checklist for 40(12)")],
        "tips": [tip("dpia", "Do I need a data protection impact assessment?",
                     "If you process personal data, a data protection impact assessment (Art. 35 GDPR) may be required. The Delegated "
                     "Act names it among the elements coordinators consider for Art. 40(4) access; if your institution has one for "
                     "this project, mention it.", DA, "Delegated Act on data access, Art. 9(4)(a)")],
    },
    "funding_commercial_interests": {
        "cards": [REQ_INDEP,
                  card("tip", "List every source of funding for this project, including non-financial contributions such as data, "
                       "computing time or staff.", PP14)],
        "tips": [tip("independence", "What counts as independence from commercial interests?",
                     "The DSA gives no detailed test. Say who funds the project, whether any funder can influence the research or its "
                     "publication, and that the data is used for research only. For Art. 40(4), evidence can be the organisation's "
                     "statutes or annual reports.", PP14, "Weizenbaum Policy Paper 14 (2025), on evidence for Art. 40(4)")],
    },
    "affiliation": {
        "cards": [TIP_NOT_AFFIL],
        "tips": [tip("affiliation-evidence", "What can I use as evidence of affiliation?",
                     "For example an employment contract or another document that proves your legal association with the "
                     "organisation.", PP14)],
    },
    "collaboration": {
        "cards": [card("tip", "Applications are made per research project. If others work with the data, name them and say how the "
                       "data is shared or processed jointly.", FAQ)],
    },
    "technical": {
        "cards": [card("tip", "Access modalities range from graphical interfaces and APIs to secure processing environments, dedicated "
                       "datasets and permissioned scraping. Ask for the one your analysis needs.", PP14)],
        "tips": [tip("scraping", "May I scrape publicly accessible data?",
                     "The Commission considers a contractual ban on independent access, such as scraping, contrary to Art. 40(12). "
                     "Platforms can still block scrapers they don't recognise; asking for permission, e.g. a whitelisted IP address, "
                     "reduces that risk.", XFINE)],
    },
}

MAIN = {
    "research-sysrisk": {
        "cards": [REQ_40_12,
                  card("tip", "Name the Art. 34(1) category: illegal content; fundamental rights; civic discourse, electoral processes "
                       "and public security; or gender-based violence, public health, minors and well-being.", DSA, "Art. 34(1) DSA"),
                  card("tip", "Link your question to a factor the platform controls, such as recommender systems, content moderation, "
                       "terms and conditions, advertising or data practices.", DSA, "Art. 34(2) DSA")],
        "tips": [tip("sysrisk-how-specific", "How specific must the link to systemic risks be?",
                     "The research must contribute to detecting, identifying or understanding systemic risks in the EU. It may study "
                     "how the service is used, not only its design, and may include wider geographic contexts where that strengthens "
                     "the understanding of risks in the EU.", XFINE)],
    },
    "research-summary": {
        "cards": [card("tip", "Most platforms ask for the research problem, the data you need, the timeline, milestones and expected "
                       "outcomes in this one text.", ("LinkedIn L19, YouTube Y15 application forms", ""))],
    },
    "research-abstract": {
        "cards": [card("tip", "Keep to the essentials: the risk you study, the data, and what you will find out. Some platforms allow "
                       "only 250 characters.", ("LinkedIn L19 application form", ""))],
    },
    "data-requested": {
        "cards": [card("tip", "Describe the format and scope of the data and, where possible, the specific attributes, metadata and "
                       "documentation you need.", DA, "Delegated Act on data access, Art. 8(c) (Art. 40(4)); platforms ask the same"),
                  card("pitfall", "Data catalogues may be incomplete: request what your research needs even if the platform's "
                       "documentation doesn't list it.", PP14)],
    },
    "data-necprop": {
        "cards": [REQ_NECPROP,
                  card("pitfall", "Requesting long periods or all available fields without saying why. Tie each data type and the time "
                       "frame to a step of your research.", DSA, "Art. 40(8)(e) DSA")],
    },
    "data-acc-end": {
        "cards": [card("tip", "Match the access period to your research activities: platforms check that the time frame is necessary "
                       "and proportionate.", DSA, "Art. 40(8)(e), 40(12) DSA")],
    },
    "funding-sources": {
        "cards": [card("requirement", "Your application must disclose the funding of the research. Art. 40(12) applies this condition "
                       "of Art. 40(8)(c).", DSA, "Art. 40(8)(c), 40(12) DSA"),
                  card("tip", "Include non-financial contributions such as data, computing time or staff.", PP14)],
    },
    "commercial-interests-binary": {"cards": [REQ_INDEP]},
    "commercial-purpose-binary": {"cards": [REQ_INDEP]},
    "commercial-interests-text": {
        "cards": [card("tip", "Say who funds and controls the project, whether any funder has a say in the research or its publication, "
                       "and that the data is used for research only.", PP14)],
    },
    "tom-general": {
        "cards": [REQ_SECURITY,
                  card("tip", "Cover network security, encryption, access control, backups, data integrity, incident response, the "
                       "storage period and deletion plan, who may access the data, and training on data protection.", DA,
                       "Delegated Act on data access, Art. 9(4) (Art. 40(4)); a useful checklist for 40(12)")],
    },
    "tom-storage-end": {
        "cards": [card("tip", "Give a deletion date or rule, and how the data will be destroyed.", DA,
                       "Delegated Act on data access, Art. 9(4)(c)")],
    },
    "tom-storagelocation": {
        "cards": [card("tip", "Name where the data is stored (institution, country, cloud provider and region) and who can access it.",
                       DA, "Delegated Act on data access, Art. 9(4)(b), (d)")],
    },
    "tom-evidence": {
        "cards": [card("tip", "A data protection impact assessment, a data management plan or your institution's security policies can "
                       "serve as evidence.", DA, "Delegated Act on data access, Art. 9(4)(a)")],
    },
    "org-affil-binary": {"cards": [TIP_NOT_AFFIL]},
    "org-evidence": {"cards": [card("tip", "For example an employment contract or another document that proves your legal association "
                                    "with the organisation.", PP14)]},
    "collab-list": {"cards": [card("tip", "Name everyone who will work with the data, and say how it is shared or processed jointly.", FAQ)]},
    "research-publication-binary": {
        "cards": [card("tip", "Art. 40(12) does not require you to publish your results, unlike Art. 40(4) (Art. 40(8)(g)). Platforms "
                       "often ask anyway how results will be shared.", DSA, "Art. 40(8)(g), 40(12) DSA")],
    },
    "research-ethics": {
        "cards": [card("tip", "The DSA does not require ethics approval. If a review board approved the project, its decision shows how "
                       "risks to users are handled.", DSA, "Art. 40(8), 40(12) DSA")],
    },
    "tech-client-ip": {
        "cards": [card("tip", "A whitelisted IP address lets the platform recognise your scraper, so it is less likely to be blocked.", XFINE)],
    },
    "accmod": {
        "cards": [card("tip", "Access modalities range from graphical interfaces and APIs to secure processing environments, dedicated "
                       "datasets and permissioned scraping. Ask for the one your analysis needs.", PP14)],
    },
    "confirmation-4012": {"cards": [REQ_40_12]},
}


def add(obj: dict, help_: dict, where: str, log: list[str]) -> None:
    for t in help_.get("tips", []):
        if not any(x.get("id") == t["id"] for x in obj.setdefault("tips", [])):
            obj["tips"].append(dict(t)); log.append(f"{where}: tip {t['title']}")
    for c in help_.get("cards", []):
        if not any(x.get("body") == c["body"] for x in obj.setdefault("cards", [])):
            obj["cards"].append(dict(c)); log.append(f"{where}: {c['tone']} card")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=gt.GROUND_TRUTH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = gt.load(args.file)
    # group help now lives on the wizard sections (flow), which start with the group keys
    groups = {st["key"]: st for st in gt.flow(data)}
    mains = {m["key"]: m for m in data["main_questions"]}
    log: list[str] = []
    for key, h in GROUPS.items():
        if key in groups:
            add(groups[key], h, f"group {key}", log)
        else:
            log.append(f"! no wizard section {key}, skipped")
    for key, h in MAIN.items():
        if key in mains:
            add(mains[key], h, key, log)
        else:
            log.append(f"! no MAIN question {key}, skipped")
    errors = gt.validate(data)
    if errors:
        print("not written, the result is invalid:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    if not args.dry_run:
        gt.dump(data, args.file)
    print("\n".join(log) or "nothing new")
    return 0


if __name__ == "__main__":
    sys.exit(main())
