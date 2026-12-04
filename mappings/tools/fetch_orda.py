#!/usr/bin/env python3
"""Snapshot ORDA (https://w3id.org/orda) terms into mappings/orda_terms.json.

    python3 mappings/tools/fetch_orda.py --file mappings/ORDA.merged.ttl  # the merged 1.1.0 draft
    python3 mappings/tools/fetch_orda.py                                  # the published ORDA.ttl

The editor uses the snapshot for its ORDA term picker. Parsing relies on the
Protégé layout of ORDA.ttl (one "###  <IRI>" comment above each declaration),
so no RDF library is needed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gt  # noqa: E402

TTL_URL = "https://jakemlstein.github.io/ORDA/ORDA.ttl"
KINDS = {
    "owl:Class": "class",
    "owl:ObjectProperty": "object-property",
    "owl:DatatypeProperty": "datatype-property",
    "owl:AnnotationProperty": "annotation-property",
    "owl:NamedIndividual": "individual",
}
LITERAL = r'"((?:[^"\\]|\\.)*)"'


def literal(block: str, predicate: str) -> str:
    m = re.search(re.escape(predicate) + r"\s+" + LITERAL, block)
    return m.group(1).replace('\\"', '"') if m else ""


def objects(block: str, predicate: str) -> list[str]:
    pattern = r"(?:rdf:type|(?<=\s)a)" if predicate == "rdf:type" else re.escape(predicate)
    m = re.search(pattern + r"\s+([^;]+?)\s*(?:;|\.\s*$)", block, re.S)
    if not m or m.group(1).startswith('"'):
        return []
    if m.group(1).startswith("["):
        return ["(anonymous class expression)"]
    return [o.strip() for o in m.group(1).split(",") if o.strip()]


def parse(ttl: str) -> dict:
    version = re.search(r"owl:versionIRI\s+<([^>]+)>", ttl)
    info = re.search(r'owl:versionInfo\s+"([^"]+)"', ttl)
    prefixes = dict(re.findall(r"@prefix\s+([\w-]*):\s+<([^>]+)>", ttl))
    terms = []
    for chunk in re.split(r"^###\s+", ttl, flags=re.M)[1:]:
        iri, _, body = chunk.partition("\n")
        iri = iri.strip()
        if not iri.startswith("http") or " " in iri:
            continue
        body = body.split("\n\n\n")[0]
        types = [KINDS[t] for t in objects(body, "rdf:type") if t in KINDS]
        if not types:
            continue
        curie = iri
        for prefix, ns in sorted(prefixes.items(), key=lambda kv: -len(kv[1])):  # most specific first
            if prefix and iri.startswith(ns):
                curie = f"{prefix}:{iri[len(ns):]}"
                break
        terms.append({
            "iri": iri,
            "curie": curie,
            "kind": types[0],
            "label": literal(body, "rdfs:label") or literal(body, "skos:prefLabel"),
            "definition": literal(body, "skos:definition") or literal(body, "rdfs:comment"),
            "domain": objects(body, "rdfs:domain"),
            "range": objects(body, "rdfs:range"),
            "parents": objects(body, "rdfs:subClassOf") + objects(body, "rdfs:subPropertyOf"),
            "orda": iri.startswith("https://w3id.org/orda#"),
            "deprecated": bool(re.search(r"owl:deprecated\s+(true|\"true\")", body)),
            "proposed": bool(re.search(r'term_status\s+"proposed"', body)),
        })
    terms.sort(key=lambda t: (not t["orda"], t["kind"], t["curie"].lower()))
    return {
        "prefixes": {p: ns for p, ns in sorted(prefixes.items()) if p},
        "source": TTL_URL,
        "version": version.group(1) if version else (info.group(1) if info else ""),
        "terms": terms,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, help="local ORDA.ttl instead of downloading")
    ap.add_argument("--url", default=TTL_URL)
    ap.add_argument("--out", type=Path, default=gt.ORDA_TERMS)
    args = ap.parse_args()
    if args.file:
        ttl = args.file.read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(args.url, timeout=30) as resp:  # noqa: S310 (fixed https URL)
            ttl = resp.read().decode("utf-8")
    data = parse(ttl)
    data["source"] = args.url if args.file is None else str(args.file)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    own = sum(t["orda"] for t in data["terms"])
    print(f"wrote {args.out}: {len(data['terms'])} terms ({own} orda:), version {data['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
