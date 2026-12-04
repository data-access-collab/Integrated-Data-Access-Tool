#!/usr/bin/env python3
"""Merge ORDA 0.8.0 (CERIF-based) with ORDA 1.0.0 (FRAPO/FOAF/DPV-based) into a 1.1.0 draft.

    pip install rdflib            # the only non-stdlib dependency
    python3 mappings/tools/merge_orda.py --base mappings/ORDA.ttl --other ORDA-1.0.0.ttl \
        --out mappings/ORDA.merged.ttl --notes mappings/ORDA-merge-notes.md

Rules (see the notes file for the per-term outcome):
  * 0.8.0 is the base and wins every conflict. CERIF 2 models people, organisations,
    projects, funding and publications; 1.0.0 terms for those become deprecated stubs
    pointing at their CERIF-based replacement.
  * 1.0.0 terms that 0.8.0 has no counterpart for are added unchanged (justification,
    DPV measures, access period, platform accounts, platform individuals, status scheme).
  * 1.0.0 terms that duplicate 0.8.0's process or risk model become deprecated stubs,
    with owl:equivalentClass / equivalentProperty / inverseOf where the match is exact,
    so data written against 1.0.0 stays interpretable.
  * For terms in both versions, 1.0.0 contributes only what 0.8.0 lacks: a missing
    comment/definition/seeAlso, restrictions on properties added from 1.0.0, and the DPV
    axioms of orda:DataManagementPlan (DPV models data security).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS
from rdflib.collection import Collection

ORDA = Namespace("https://w3id.org/orda#")
ONTOLOGY = URIRef("https://w3id.org/orda")
CERIF = "https://w3id.org/cerif2/"
DPV = Namespace("https://w3id.org/dpv/owl#")
VANN = Namespace("http://purl.org/vocab/vann/")
VERSION = "1.1.0"

# --- 1.0.0-only terms added as they are -------------------------------------------------
ADD = {
    # Art. 40(8)(e) necessity/proportionality demonstration (DPV justification)
    "AccessJustification", "NecessityStatement", "ProportionalityStatement", "hasAccessJustification",
    # proposed access period of a request
    "accessStartDate", "accessEndDate",
    # research-side safeguards documented with DPV
    "appliesMeasure", "hasMeasure", "StandardContractualClauses", "TransferImpactAssessment",
    "EthicalReview",
    # platform accounts and ActivityStreams-typed platform data
    "PlatformAccount", "hasAccount", "hasActivities", "containsHistory",
    # current request status (snapshot); history is 0.8.0's process model
    "RequestStatusScheme", "requestStatus", "StatusSubmitted", "StatusUnderAssessment",
    "StatusReasonedRequestFormulated", "StatusAmendmentRequested", "StatusAmendmentAccepted",
    "StatusAmendmentRejected", "StatusInMediation", "StatusDataProvided", "StatusRejected",
    "StatusTerminated",
}
ADD_SUFFIX = ("VLOP", "VLOSE")  # named platform individuals, e.g. orda:TikTokVLOP

# --- 1.0.0-only terms deprecated: name -> (reason, replacement, exact-match relation) ----
C = lambda local: URIRef(CERIF + local)  # noqa: E731
O = lambda local: ORDA[local]  # noqa: E731
DEPRECATE = {
    # CERIF territory
    "affiliatedWith": ("CERIF", O("hasAffiliationStatement"), None),
    "hasAffiliatedResearcher": ("CERIF", O("hasContribution"), None),
    "hasParticipant": ("CERIF", O("hasContribution"), None),
    "participatesIn": ("CERIF", O("hasContribution"), None),
    "projectTitle": ("CERIF", C("Project#name"), None),
    "projectStartDate": ("CERIF", O("hasDateRange"), None),
    "projectEndDate": ("CERIF", O("hasDateRange"), None),
    # duplicates of 0.8.0's process model
    "DSCofEstablishment": ("process", O("DigitalServicesCoordinatorOfEstablishment"), OWL.equivalentClass),
    "DSCofMemberState": ("process", O("DigitalServicesCoordinatorOfMemberState"), OWL.equivalentClass),
    "issuedBy": ("process", O("formulatedBy"), OWL.equivalentProperty),
    "requestedBy": ("process", O("amendmentRequestedBy"), OWL.equivalentProperty),
    "resultsFrom": ("process", O("resultsIn"), OWL.inverseOf),
    "isTargetOf": ("process", O("targets"), OWL.inverseOf),
    "hasDirectRequest": ("process", O("requestedFrom"), OWL.inverseOf),
    "submittedRequest": ("process", O("submittedBy"), None),
    "amendmentOutcome": ("process", O("hasDecision"), None),
    "StatusEvent": ("process", O("ProcessActivity"), None),
    "hasStatusEvent": ("process", O("hasPhase"), None),
    "eventActor": ("process", O("performedBy"), None),
    "eventDate": ("process", O("hasStartInstant"), None),
    "eventStatus": ("process", O("requestStatus"), None),
    # data catalogue duplicates
    "catalogueEntry": ("catalogue", O("hasDistribution"), OWL.equivalentProperty),
    "isCatalogueEntryOf": ("catalogue", O("hasDistribution"), OWL.inverseOf),
    "dataCatalogueOf": ("catalogue", O("hasDataCatalogue"), OWL.inverseOf),
    "dataRequestedBy": ("catalogue", O("requestsData"), OWL.inverseOf),
    # duplicates of 0.8.0's Art. 34/35 vocabulary model
    "SystemicRisk": ("risk", O("SystemicRiskCategory"), None),
    "PublicWellbeingRisk": ("risk", O("PhysicalMentalWellbeingRisk"), None),
    "SystemicRiskMitigationMeasure": ("risk", O("MitigationMeasureCategory"), None),
    "hasSystemicRisk": ("risk", O("addressesSystemicRiskCategory"), None),
    "questionInvestigates": ("risk", O("investigates"), None),
    "mitigatesRisk": ("risk", None, None),
    "riskArisesOn": ("risk", None, None),
    "hasMitigationMeasure": ("risk", None, None),
    "assessesMitigation": ("risk", O("assessesMitigationMeasures"), None),
    "assessesMitigationMeasure": ("risk", O("assessesMitigationMeasureCategory"), None),
}
REASONS = {
    "CERIF": "People, organisations, projects, funding and publications are modelled with CERIF 2.",
    "process": "Covered by the process model (OWL Time phases, PROV activities).",
    "catalogue": "Covered by orda:hasDistribution / orda:hasDataCatalogue.",
    "risk": "Covered by the Art. 34(1)/35 vocabularies (orda:SystemicRiskCategory, orda:MitigationMeasureCategory).",
}
# text in added 1.0.0 comments that the merge makes wrong
COMMENT_FIXES = {
    "requestStatus": ("For full history, see orda:hasStatusEvent.",
                      "For the full history, see the process phases and activities (orda:hasPhase)."),
    "hasAccount": ("ORDA researchers are typed foaf:Person",
                   "ORDA researchers are typed cerif:Person"),
}
ANNOTATIONS = (RDFS.comment, SKOS.definition, RDFS.seeAlso)


def closure(g: Graph, node, into: Graph) -> None:
    """Copy node's triples plus the blank nodes they reach."""
    for t in g.triples((node, None, None)):
        into.add(t)
        if isinstance(t[2], BNode):
            closure(g, t[2], into)


def mentions(g: Graph, node, names: set[URIRef]) -> bool:
    for _, p, o in g.triples((node, None, None)):
        if p in names or o in names:
            return True
        if isinstance(o, BNode) and mentions(g, o, names):
            return True
    return False


def signature(g: Graph, term: URIRef) -> tuple:
    """Domain and range of a term; blank nodes (class expressions) only count as present."""
    def part(p):
        return tuple(sorted(str(o) if isinstance(o, URIRef) else "_:" for o in g.objects(term, p)))
    return part(RDFS.domain), part(RDFS.range)


def orda_terms(g: Graph) -> set[URIRef]:
    return {s for s in g.subjects() if isinstance(s, URIRef) and str(s).startswith(str(ORDA)) and s != ORDA[""]}


def declared(g: Graph, iri: URIRef) -> bool:
    return (iri, RDF.type, None) in g


VS_STATUS = URIRef("http://www.w3.org/2003/06/sw-vocab-status/ns#term_status")


def add_proposed(out: Graph, proposed: Graph, log: list[tuple[str, str, str]]) -> None:
    """Add terms proposed for this version (vs:term_status "proposed") and fit the
    request status property to them: new statuses join its closed range, and the
    current status can sit on an access case as well as on a request."""
    for prefix, ns in proposed.namespaces():
        if prefix:
            out.bind(prefix, ns, override=False)
    for t in proposed:
        out.add(t)
    for term in sorted(proposed.subjects(VS_STATUS, Literal("proposed"))):
        label = next(proposed.objects(term, RDFS.label), "")
        log.append((term.fragment, "proposed", str(label)))
    new_statuses = [s for s in proposed.subjects(SKOS.inScheme, ORDA.RequestStatusScheme)]
    status = ORDA.requestStatus
    for rng in list(out.objects(status, RDFS.range)):
        members = list(out.objects(rng, OWL.oneOf))
        if members:
            col = Collection(out, members[0])
            for st in sorted(set(new_statuses) - set(col)):
                col.append(st)
    if (ORDA.AccessCase, RDF.type, OWL.Class) in proposed:
        for d in list(out.objects(status, RDFS.domain)):
            out.remove((status, RDFS.domain, d))
        union = BNode()
        out.add((status, RDFS.domain, union))
        out.add((union, RDF.type, OWL.Class))
        lst = BNode()
        Collection(out, lst, [ORDA.DataAccessRequest, ORDA.AccessCase])
        out.add((union, OWL.unionOf, lst))
        log.append(("requestStatus", "extended", "proposed: range includes the proposed statuses; domain also orda:AccessCase"))


def merge(base: Graph, other: Graph) -> tuple[Graph, list[tuple[str, str, str]]]:
    out = Graph()
    for prefix, ns in base.namespaces():
        out.bind(prefix, ns, override=True)
    for t in base:
        out.add(t)
    for prefix, ns in [("orda", str(ORDA)), ("dpv", str(DPV)), ("as", "https://www.w3.org/ns/activitystreams#"),
                       ("loc", "https://w3id.org/dpv/loc#"), ("skos", str(SKOS)), ("vann", str(VANN)),
                       ("cerif", CERIF), ("dcterms", str(DCTERMS))]:
        out.bind(prefix, ns, override=True)
    log: list[tuple[str, str, str]] = []
    base_terms, other_terms = orda_terms(base), orda_terms(other)
    only_other = other_terms - base_terms

    added = {ORDA[n] for n in ADD} | {t for t in only_other if str(t).endswith(ADD_SUFFIX)}
    unhandled = only_other - added - {ORDA[n] for n in DEPRECATE}
    if unhandled:
        sys.exit("1.0.0 terms without a merge rule: " + ", ".join(sorted(t.fragment for t in unhandled)))

    for t in sorted(added):
        closure(other, t, out)
        log.append((t.fragment, "added", "from 1.0.0"))
    for name, (old, new) in COMMENT_FIXES.items():
        for c in list(out.objects(ORDA[name], RDFS.comment)):
            out.remove((ORDA[name], RDFS.comment, c))
            out.add((ORDA[name], RDFS.comment, Literal(str(c).replace(old, new), lang=c.language)))

    for name, (why, repl, relation) in DEPRECATE.items():
        term = ORDA[name]
        if repl is not None and not (declared(base, repl) or declared(out, repl) or str(repl).startswith(CERIF)):
            sys.exit(f"replacement for {name} not found: {repl}")
        for kind in other.objects(term, RDF.type):
            out.add((term, RDF.type, kind))
        for label in other.objects(term, RDFS.label):
            out.add((term, RDFS.label, label))
        out.add((term, RDFS.isDefinedBy, ONTOLOGY))
        out.add((term, OWL.deprecated, Literal(True)))
        note = f"Deprecated in {VERSION}. {REASONS[why]}"
        if repl is not None:
            out.add((term, DCTERMS.isReplacedBy, repl))
            note += f" Use {out.namespace_manager.normalizeUri(repl)} instead."
        if relation is not None:
            out.add((term, relation, repl))
        out.add((term, RDFS.comment, Literal(note, lang="en")))
        log.append((name, "deprecated", note.removeprefix(f"Deprecated in {VERSION}. ")))

    # terms in both versions: 0.8.0 wins, 1.0.0 fills gaps
    kept_new = {ORDA[n] for n in ADD}
    for t in sorted(base_terms & other_terms):
        changes = []
        same_meaning = signature(base, t) == signature(other, t)
        for p in ANNOTATIONS:
            if same_meaning and not any(out.objects(t, p)):
                for o in other.objects(t, p):
                    out.add((t, p, o))
                    changes.append(f"{out.namespace_manager.normalizeUri(p)} from 1.0.0")
        for sup in other.objects(t, RDFS.subClassOf):
            if isinstance(sup, BNode) and mentions(other, sup, kept_new):
                out.add((t, RDFS.subClassOf, sup))
                closure(other, sup, out)
                changes.append("restriction on " + ", ".join(
                    sorted({out.namespace_manager.normalizeUri(o) for o in other.objects(sup, OWL.onProperty)})))
        if t == ORDA.DataManagementPlan:  # DPV models data security
            for sup in other.objects(t, RDFS.subClassOf):
                if sup not in set(out.objects(t, RDFS.subClassOf)):
                    out.add((t, RDFS.subClassOf, sup))
                    if isinstance(sup, BNode):
                        closure(other, sup, out)
            changes.append("DPV storage and TOM axioms from 1.0.0")
        if changes:
            log.append((t.fragment, "extended", "; ".join(dict.fromkeys(changes))))

    # ontology header
    for p in (OWL.versionInfo, OWL.versionIRI, DCTERMS.creator):
        out.remove((ONTOLOGY, p, None))
    out.add((ONTOLOGY, OWL.versionInfo, Literal(f"{VERSION}-draft")))
    out.add((ONTOLOGY, OWL.versionIRI, URIRef(f"https://w3id.org/orda/{VERSION}")))
    out.add((ONTOLOGY, OWL.priorVersion, URIRef("https://w3id.org/orda/1.0.0")))
    out.add((ONTOLOGY, OWL.imports, URIRef("https://w3id.org/dpv/2.3/owl#")))
    for creator in other.objects(ONTOLOGY, DCTERMS.creator):
        out.add((ONTOLOGY, DCTERMS.creator, creator))
    out.add((ONTOLOGY, VANN.preferredNamespacePrefix, Literal("orda")))
    out.add((ONTOLOGY, VANN.preferredNamespaceUri, Literal(str(ORDA))))
    out.add((ONTOLOGY, RDFS.comment, Literal(
        f"Draft {VERSION}: merges 0.8.0 (CERIF 2 research metadata, OWL Time/PROV process model, "
        "SHACL vocabularies) with the DPV safeguards, access period, justification, platform "
        "accounts, platform individuals and request status scheme of 1.0.0. 1.0.0 terms replaced "
        "by the merge are kept as owl:deprecated with dcterms:isReplacedBy.", lang="en")))
    return out, log


KNOWN_PREFIXES = {
    "http://data.europa.eu/eli/ontology#": "eli",
    "http://www.w3.org/ns/dqv#": "dqv",
    "https://w3id.org/dpv/legal/eu#": "legal-eu",
    "http://purl.org/dc/terms/": "dcterms",
}


def bind_all_namespaces(g: Graph) -> None:
    """Give every namespace in use a stable prefix, so per-block serialisation never
    invents ns1:, ns2: … differently per block (CERIF 2 has one namespace per class)."""
    bound = {str(ns) for _, ns in g.namespaces()}
    taken = {p for p, _ in g.namespaces()}
    used = set()
    for t in g:
        for node in t:
            if isinstance(node, URIRef):
                s = str(node)
                cut = max(s.rfind("#"), s.rfind("/"))
                if 0 < cut < len(s) - 1:
                    used.add(s[: cut + 1])
    for ns in sorted(used - bound):
        if ns in KNOWN_PREFIXES:
            prefix = KNOWN_PREFIXES[ns]
        elif ns.startswith(CERIF) and ns != CERIF:
            prefix = "cerif-" + ns[len(CERIF):].rstrip("#/").lower().replace("_", "-")
        else:
            continue  # left to the serializer, checked below
        if prefix in taken:
            prefix += "2"
        g.bind(prefix, ns, override=False)
        taken.add(prefix)


SECTIONS = [
    ("Annotation properties", OWL.AnnotationProperty),
    ("Object Properties", OWL.ObjectProperty),
    ("Data properties", OWL.DatatypeProperty),
    ("Classes", OWL.Class),
    ("Individuals", None),
]


def serialize(g: Graph) -> str:
    """Turtle in Protégé layout: one '###  <IRI>' block per named subject, grouped by kind."""
    bind_all_namespaces(g)
    bindings = list(g.namespaces())
    header: dict[str, str] = {}

    def block(s) -> str:
        sub = Graph(bind_namespaces="none")
        for p, n in bindings:
            sub.bind(p, n, override=True)
        closure(g, s, sub)
        lines = []
        for line in sub.serialize(format="turtle").splitlines():
            m = re.match(r"@prefix ([\w.-]*): <([^>]+)> \.", line)
            if m:
                if header.setdefault(m.group(1), m.group(2)) != m.group(2):
                    sys.exit(f"prefix {m.group(1)} bound to two namespaces")
            elif line.strip():
                lines.append(line)
        return "\n".join(lines)

    parts = [block(ONTOLOGY) + "\n\n"]
    done = {ONTOLOGY}
    subjects = sorted({s for s in g.subjects() if isinstance(s, URIRef)}, key=lambda s: str(s).lower())
    for title, kind in SECTIONS:
        members = [s for s in subjects if s not in done and (kind is None or (s, RDF.type, kind) in g)]
        if not members:
            continue
        parts.append("#" * 65 + f"\n#    {title}\n" + "#" * 65 + "\n\n")
        for s in members:
            parts.append(f"###  {s}\n{block(s)}\n\n\n")
            done.add(s)
    generated = [p for p in header if re.fullmatch(r"ns\d+", p)]
    if generated:
        sys.exit("unbound namespaces: " + ", ".join(header[p] for p in generated))
    prefixes = "".join(f"@prefix {p}: <{n}> .\n" for p, n in sorted(header.items()))
    return prefixes + f"@base <{ORDA}> .\n\n" + "".join(parts)


def notes(log: list[tuple[str, str, str]], base: Graph, other: Graph) -> str:
    rows = {"added": [], "deprecated": [], "extended": [], "proposed": []}
    for name, action, detail in log:
        rows[action].append(f"| `orda:{name}` | {detail} |")
    return "\n".join([
        f"# ORDA {VERSION} draft: merge notes", "",
        "Generated by `mappings/tools/merge_orda.py` from ORDA 0.8.0 (`mappings/ORDA.ttl`, base) "
        "and ORDA 1.0.0 (https://w3id.org/orda/1.0.0).", "",
        "## Rules", "",
        "- **0.8.0 is the base and wins every conflict.**",
        "- **CERIF 2 models people, organisations, projects, funding and publications.** "
        "1.0.0's FRAPO/FOAF-based terms for these are deprecated and point at the CERIF-based replacement.",
        "- **1.0.0 terms without a counterpart in 0.8.0 are added unchanged.** "
        "That covers DPV safeguards, the access period, the Art. 40(8)(e) justification, "
        "platform accounts, named platform individuals and the request status scheme.",
        "- **1.0.0 terms that duplicate 0.8.0's process or risk model are deprecated.** "
        "Where the match is exact, an `owl:equivalentClass`, `owl:equivalentProperty` or "
        "`owl:inverseOf` axiom keeps data written against 1.0.0 interpretable.",
        "- **For terms in both versions, 1.0.0 only fills gaps.** It contributes a missing comment (only where both versions give the same domain and range), "
        "restrictions on the added properties, and DPV's data-security axioms on `orda:DataManagementPlan`.",
        "",
        f"0.8.0 has {len(orda_terms(base))} `orda:` terms and 1.0.0 has {len(orda_terms(other))}.", "",
        f"## Added from 1.0.0 ({len(rows['added'])})", "", "| Term | |", "|---|---|", *rows["added"], "",
        f"## Deprecated 1.0.0 terms ({len(rows['deprecated'])})", "", "| Term | Reason and replacement |",
        "|---|---|", *rows["deprecated"], "",
        f"## Terms in both versions extended from 1.0.0 ({len(rows['extended'])})", "", "| Term | Added |",
        "|---|---|", *rows["extended"], "",
        f"## Proposed new terms ({len(rows['proposed'])})", "",
        "From `ORDA.proposed.ttl`; each carries `vs:term_status \"proposed\"` until agreed.", "",
        "- **Access case:** the record of everything about one request, distinct from the request and the process.",
        "- **Issues:** problems a researcher raises about data access.",
        "- **Explicit status:** `orda:resultingStatus` on process activities; the history stays in 0.8.0's activities.",
        "- **Missing Art. 40(12) steps:** withdraw, request/provide information, with matching statuses.",
        "- **Service vs. provider:** `orda:providedBy` from a designated service to its provider.", "",
        "| Term | Label |", "|---|---|", *rows["proposed"], "",
        "## Open points", "",
        "- **Service vs. provider.** `orda:VeryLargeOnlinePlatform` is a subclass of `orda:DataProvider`, "
        "although the DSA designates services; `orda:providedBy` is proposed, the class hierarchy is unchanged.",
        "- **Version.** This is a draft. The IRI `https://w3id.org/orda/1.1.0` is not registered yet.",
        "- **Shapes.** `ORDA.shacl.ttl` from 0.8.0 still applies unchanged. 1.0.0's cardinality axioms "
        "(access period, justification on a data access request) could become SHACL shapes too.",
        "- **Gaps.** Terms the application forms need but neither version has "
        "(preferred name, phone, CV, degree, collaboration, technical setup) are listed in "
        "`mappings/export/orda/orda_gaps.md` after an export.",
        "",
    ])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, required=True, help="ORDA 0.8.0 (CERIF-based)")
    ap.add_argument("--other", required=True, help="ORDA 1.0.0 file or URL")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--proposed", type=Path, help="Turtle file with proposed new terms")
    args = ap.parse_args()
    base = Graph().parse(args.base)
    other = Graph().parse(args.other, format="turtle")
    merged, log = merge(base, other)
    if args.proposed:
        add_proposed(merged, Graph().parse(args.proposed), log)
    text = serialize(merged)
    Graph().parse(data=text, format="turtle")  # must round-trip
    args.out.write_text(text, encoding="utf-8")
    args.notes.write_text(notes(log, base, other), encoding="utf-8")
    print(f"wrote {args.out} ({len(merged)} triples) and {args.notes}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
