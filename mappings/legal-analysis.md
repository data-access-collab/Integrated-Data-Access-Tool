# Terms researchers must accept for platform data access (Art. 40(12) DSA)

Status: 3 December 2026. This compares the research terms of TikTok, YouTube, X, Google, Meta, LinkedIn and AliExpress, and the opt-ins on their application forms, against what Art. 40(12) DSA and the GDPR actually require.

It builds on the AWO report for the Mozilla Foundation, *Towards Fairer Terms for Data Access under Article 40(12) DSA* (2025), and on AWO's **model Research Data Sharing Agreement** ("the model"). It adds:
- Google, AliExpress, SHEIN and Booking.com, which AWO did not cover;
- newer versions of the terms: TikTok January 2026, Meta's Research Tools Terms of December 2025 (AWO analysed Meta's older ICPSR agreement), AliExpress March 2025;
- what each application form makes you tick;
- **the European Commission's enforcement of Art. 40(12)**, which now backs several of the ratings:
  - its **non-compliance decision against X** of 5 December 2025: the first under the DSA, with a €120 million fine;
  - its preliminary findings against Meta and TikTok of 24 October 2025;
  - AliExpress's commitments, made binding on 18 June 2025;
  - X's action plan, accepted on 15 July 2026.

**This is not legal advice.** Clauses are paraphrased, with section numbers. Read the document before relying on a point; every text is in `mappings/legal/` (see [Sources](#sources)).

Contents:
1. [Before you apply: per platform](#1-before-you-apply-per-platform)
2. [How to read the ratings](#2-how-to-read-the-ratings)
3. [Overview matrix](#3-overview-matrix)
4. [By issue](#4-by-issue)
5. [Platform notes: documents, parties, form questions](#5-platform-notes)
6. [Gaps and open questions](#6-gaps-and-open-questions)
7. [For idat](#7-for-idat)
8. [Sources](#sources)

---

## 1. Before you apply: per platform

What to check, who has to sign, and what to ask for. "Ask for" cites the model clause that shows what a fair term looks like.

### TikTok

- **Who signs:** you agree **for yourself and your institution** (form T44, T45). Involve your institution's legal office or signatory before ticking.
- **Main constraints:**
  - refresh the data **every 30 days** and delete what has disappeared (Research ToS III.3e);
  - a copy of every publication **7 days in advance**, "primarily" to screen for personal data (III.3f);
  - all data, **even aggregated or anonymised**, is confidential (IV);
  - **unlimited indemnity** (VI);
  - TikTok's Schedule C security list sets data-centre-grade standards.
- **The Compliance Certification** (T45) says you **have already done a DPIA** and consulted your DPO. Do both before applying.
- **Ask for:** a 7-day notice "solely as a courtesy", with no editorial input (model 9.1–9.2); a retention period agreed per project instead of the 30-day cycle (model Annex IB); a mutual liability cap (model 15.2).
- **Commission:** on 24 Oct 2025 it **preliminarily found TikTok in breach of Art. 40(12)**: "burdensome procedures and tools", leaving researchers with "partial or unreliable data". This is not yet a final decision.

### YouTube

- **Eligibility:** only **accredited, degree-granting, not-for-profit academic institutions**. A catch-all for institutions "required by law … to have access" may cover others (Program ToS 1.d–e).
- **Main constraints:**
  - **30-day refresh** until you freeze the data for the final analysis (7.c);
  - no aggregation of API data, and no insights into YouTube's "usage" (Developer Policies III.E.2);
  - **no scraping**, and no use of scraped data (III.E.6);
  - YouTube gets **free, unlimited use of your publications, including for marketing** (6.c);
  - **California law** (API ToS 25.11).
- **Good:** the 7-day notice is a courtesy with **no editorial input** (6.d), which matches the model.
- **Ask for:** clarity that III.E.2 doesn't stop systemic-risk analysis of YouTube's own systems; no licence over publications (model 9.4).

### X

- **Use:** limited to EU systemic-risk research "and only to the extent necessary for X to comply with its obligations under the DSA" (Developer Agreement III.H).
- **Main constraints:**
  - **no publishing on content or behaviour that violates X's policies** without permission (Developer Policy);
  - no monitoring of protests or sensitive events (XIV.B);
  - **no training or fine-tuning of "foundation or frontier" models** (III.A(k));
  - **delete within 24 h** of a request (IV.B);
  - X may **terminate for any reason** (VII.I);
  - X's liability is capped at **US$50** (XI).
- **Governing law:** Irish law and courts for EU/EEA/UK residents.
- **The Commission found X in breach of Art. 40(12)** (decision of 5 Dec 2025, recital 594). X must:
  - assess applications with real expertise, without eligibility rules on affiliation or location beyond Art. 40(12);
  - give API access **free of charge** and without undue delay;
  - **publish its default quotas**;
  - stop **contractually prohibiting scraping**: X's Terms of Service §4 bans it.

  X's action plan was accepted on 15 July 2026, with six months to implement (to about mid-January 2027). On 3 December 2026:
  - the Developer Agreement still had access tiers (III.J);
  - **X's Terms of Service (effective 9 October 2026) still ban "crawling or scraping the Services in any form, for any purpose"** without written consent (§4), in both versions, with no exception for researchers. Only the summary at the top adds "except as required by applicable law".
- **Scraping risk:** the EU version of the Terms of Service adds **liquidated damages of €15,000 per 1,000,000 posts** requested, viewed or accessed in 24 hours, for anyone who breaks the Terms (§5). The US version charges US$15,000. Until X changes §4, scraping X for Art. 40(12) research relies on the Commission's decision, not on X's terms.
- **Ask for:** confirmation that research on illegal or violating content, which is core systemic-risk research, is permitted under III.H. Cite the decision if X asks for fees, rejects you for your affiliation or location, or invokes its scraping ban.

### Google (Search, Maps, Play, Shopping)

- **Who is bound:** the Acceptable Use Policy binds **you and your institution**. Google can change it **without notice** (AUP 1–2).
- **Main constraints:**
  - **no "discussing the data of individuals who are not public figures"** (AUP 3.b.iii);
  - a written privacy policy, documented security controls and a **retention plan, max. 2 years** (AUP 3.f–g); for **Search, max. 1 year** (Search Terms I);
  - Search: **1,000 queries/day**, academics only.
- **Maps:** runs through a **Google Cloud project on your own account**, and anything outside it is **billed** (form G37–G38).
- **Play and Shopping:** you scrape from a declared IP, which the terms expressly allow.
- **Good:** the AUP guarantees that technical limits never prohibit "the publication of findings and methodology" (3.e). No licence over your outputs.
- **Ask for:** a narrower reading of 3.b.iii (aggregate findings about ordinary users); a retention period fitted to the project.

### Meta (Facebook, Instagram)

- **Access:** you need your **own personal Facebook profile** (form M28). Access is **personal: not shared even with collaborators** (Research Tools Terms 6.c).
- **Main constraints:**
  - analysis only in Meta's **clean room**; only tables, charts and code leave it (2.q, 4, 5.b.ii);
  - **no combining with any other data** unless Meta allows it (5.b.iii);
  - no text and data mining (5.b.vi);
  - no patents (5.b.ix);
  - report authority requests **within 2 days** (6.g);
  - Meta can **terminate for any or no reason** (12.a) and change the terms **without notice** (13.d);
  - **California law** (13.a).
- **Liability:** the indemnity is yours. The US$1M cap **doesn't apply to data-protection or confidentiality breaches** (9–10).
- **Good:** you **own your outputs**, and there is no pre-publication review, only a notice when you publish (2.q, 5.c).
- **Ask for:** permission to combine data, for designs that link platform data with surveys or other sources; raw-data export where the risk allows (model 5.1, 5.4.2).
- **Commission:** on 24 Oct 2025 it **preliminarily found Meta (Facebook and Instagram) in breach of Art. 40(12)**, for the same reasons as TikTok. This is not yet a final decision.

### LinkedIn

LinkedIn's DSA application form has no legal opt-in recorded. Its Research Tools terms apply once you get access.

- **Main constraints:**
  - store individual personal data **for at most 24 hours**, other data at most 1 year (LRT 4.1);
  - delete **within 10 days** of a request (4.2);
  - **no AI training** (3.1.i);
  - no use of any other LinkedIn data in the project (3.1.d);
  - no deriving sensitive information (3.2.h);
  - LinkedIn gets a **perpetual licence to publish and adapt your work** (5.1);
  - LinkedIn may **disclose information about your project to third parties** (7.4).
- **Underneath:** the research terms are incorporated into LinkedIn's **API Terms of Use** (LRT 1.1, 1.3), which apply except for the sections LRT 1.3 lists. Through them you **indemnify LinkedIn** for claims relating to your use of the APIs or content (API ToU 12.4). LinkedIn's liability is capped at **US$10,000** (12.3). LinkedIn can amend the terms on posting (10.2).
- **Good:** termination for convenience needs 30 days' notice (LRT 6.2). For EU residents, Irish law and the Dublin courts apply (API ToU 13.1). The APIs are free, but LinkedIn "may choose to" charge in the future (8.2).
- **Ask for:** confidentiality of the project; a storage period that allows analysis.

### AliExpress

- **The fairest terms in this comparison** (7 March 2025):
  - the purpose is the DSA's own (§7);
  - **downloading is allowed** (§3);
  - data **may be kept as documentation of the research** (§3);
  - sharing is allowed **as the DSA allows** (§9);
  - a pre-publication draft is only **encouraged** (§5);
  - **no indemnity** (§11).
- **Binding commitments** (Commission decision of 18 June 2025), for researchers who meet Art. 40(12):
  - to let them **scrape** public data;
  - to keep an **API with downloads**;
  - to provide **customised datasets** on request;
  - to keep an information page on data access.
- **Watch:** the licence over publications is perpetual and sublicensable, though limited to AliExpress's DSA compliance (§4). "Harmful to AliExpress or its users" is vague (§7). AliExpress can change the terms at any time (§11). The form (AE39) bundles your acceptance with a privacy consent.

### SHEIN, Booking.com

- **SHEIN:** no research terms. Submitting the form counts as reading and consenting to the privacy notice (SH1).
- **Booking.com:** only a declaration that the research is under Art. 40(12) (B3).

---

## 2. How to read the ratings

AWO's test for each term: **is it required by Art. 40(12) DSA or the GDPR, and does it constrain research?** Art. 40(12) asks only that researchers:
- meet Art. 40(8)(b)–(e): independence from commercial interests, disclosed funding, the capability to meet data security and confidentiality requirements, and necessity and proportionality;
- use the data solely for research on systemic risks (Art. 34(1)).

| Rating | Meaning |
|---|---|
| **within** | Required by or consistent with Art. 40(12)/GDPR, or close to the model agreement. |
| **beyond** | Goes beyond what Art. 40(12)/GDPR require and can constrain research (AWO's reasoning, or the plain text of the DSA/GDPR). |
| **unclear** | Vague, or its effect depends on how the platform enforces it. |
| – | No such clause in the documents we have. |

Each rating rests on the clauses quoted in [section 4](#4-by-issue).

**The Commission's decisions are the strongest basis.** AWO and the model agreement show what is fair; a Commission decision shows what Art. 40(12) requires. Where a decision covers an issue, the benchmark cites it:
- X, decision of 5 Dec 2025, chapter 6 and recital 594: eligibility, delays, fees, quotas, scraping;
- AliExpress, commitments of 18 Jun 2025: scraping, download API, datasets.

Preliminary findings (Meta and TikTok, 24 Oct 2025) are not final: they're noted, but don't decide a rating.

---

## 3. Overview matrix

| Issue | TikTok | YouTube | X | Google | Meta | LinkedIn | AliExpress |
|---|---|---|---|---|---|---|---|
| [4.1 Qualification](#41-qualification-criteria) | beyond | unclear | within | beyond | unclear | unclear | within |
| [4.2 Access method](#42-access-method-clean-rooms-downloading) | beyond | unclear | within | within | beyond | unclear | within |
| [4.3 Use restrictions](#43-use-restrictions) | beyond | beyond | beyond | beyond | beyond | beyond | unclear |
| [4.4 Monitoring and termination](#44-monitoring-suspension-termination) | beyond | beyond | beyond | beyond | beyond | unclear | within |
| [4.5 Rates and quotas](#45-rates-and-quotas) | beyond | unclear | beyond | unclear | – | unclear | – |
| [4.6 Scraping](#46-scraping) | beyond | beyond | beyond | within | unclear | beyond | within |
| [4.7 Onward sharing](#47-onward-sharing-replication-regulators) | beyond | beyond | beyond | beyond | beyond | beyond | within |
| [4.8 Data management](#48-data-management-refresh-retention-security) | beyond | beyond | beyond | unclear | unclear | beyond | within |
| [4.9 Procedural duties](#49-procedural-duties) | beyond | within | – | within | unclear | within | within |
| [4.10 Publication](#410-publication) | beyond | beyond | beyond | within | within | beyond | unclear |
| [4.11 Indemnity and liability](#411-indemnity-and-liability) | beyond | beyond | beyond | beyond | beyond | beyond | unclear |
| [4.12 Changes to the terms](#412-changes-to-the-terms) | unclear | beyond | unclear | beyond | beyond | beyond | unclear |
| [4.13 Governing law](#413-governing-law-and-venue) | unclear | beyond | unclear | beyond | beyond | unclear | unclear |
| [4.14 Costs, accounts, opt-ins](#414-costs-personal-accounts-and-the-opt-ins-on-the-form) | beyond | – | beyond | beyond | unclear | – | unclear |

Every platform goes beyond Art. 40(12) somewhere, which matches AWO's finding. X is the only one with a final Commission decision against it. Its ratings for quotas, scraping and costs rest on that decision, and should change once X implements its action plan. AliExpress comes closest to the model. TikTok, YouTube and X go beyond on most issues.

---

## 4. By issue

### 4.1 Qualification criteria

**Benchmark:** Art. 40(12) refers only to Art. 40(8)(b)–(e) and explicitly includes researchers "affiliated to not for profit bodies, organisations and associations". It does **not** require a research organisation (Art. 40(8)(a), which applies only to vetted access), academic credentials or prior experience. Model 4.3: the researcher represents exactly (b)–(e). **Commission (X decision, recital 594(a)):** eligibility requirements on "institutional affiliation and geographic location" that go beyond Art. 40(12) breach it, and so does rejecting applications without assessing them on adequate expertise in systemic-risk research.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Eligible Researcher: "demonstrable experience and expertise" in the research area and data analysis, and a "not-for-profit basis pursuant to a public-interest mission" (Research ToS I) | **beyond** (AWO) |
| YouTube | Accredited, degree-granting, not-for-profit academic institutions, or institutions "required by law … to have access" (Program ToS 1.d–e, 4.c) | **unclear**: the catch-all can cover DSA researchers, and AWO reports YouTube is flexible in practice |
| X | No criteria in the Agreement. Access "pursuant to … Article 40" (III.H) | **within** |
| Google | Search: accredited, degree-granting higher education only (programme page). AUP: "eligible researchers" undefined | **beyond** for Search |
| Meta | Access only for an Approved Purpose "as authorized by Meta in its sole discretion" (2.c). The older ICPSR agreement AWO analysed required a PhD; the current Terms don't | **unclear** |
| LinkedIn | "All aspects of your Research Project" may be vetted and approved, including privacy and security practices, "unless otherwise prohibited by applicable law" (LRT 2.1) | **unclear** |
| AliExpress | Researchers "who meet the requirements under Article 40 of the DSA" (preamble) | **within** |

**Why it matters:** criteria that are too strict exclude civil-society researchers whom Art. 40(12) covers. Vague ones let the platform decide case by case. AWO reports delays used to run out the clock: X refused DRI's request on the 2025 German election after long delays.

### 4.2 Access method, clean rooms, downloading

**Benchmark:** Art. 40(12) requires access to publicly accessible data, "including, where technically possible, to real-time data". Model 5.1: security proportionate to the risk, and "a secure research environment or clean room shall not be a default requirement". Model 5.4.2: the ability "to export and download raw data". Under its commitments made binding by the Commission (June 2025), AliExpress keeps an API that allows researchers to download data.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | "not access any data … other than through the TikTok Research Tools" (III.1). Data on under-18s only in TikTok's environment (III.4). AWO describes a two-stage clean-room process for civil-society researchers | **beyond** |
| YouTube | API access. No download or storage of **audiovisual content** without approval (Developer Policies III.E.1) | **unclear**: metadata is fine, video analysis is not |
| X | API. No restriction on where data is processed | **within** |
| Google | Search: API. Maps: your own GCP project. Play/Shopping: scraping from a declared IP (form G37–G43) | **within** |
| Meta | Meta Data stays in Meta's environment. "No attempt to export or download Meta Data" (5.b.ii). Only Research Outputs leave it, under an Import & Export Policy we don't have (4) | **beyond** |
| LinkedIn | Research Tools only. No access for third parties. Data use per the tools' documentation (LRT 1.2, 3.1) | **unclear** |
| AliExpress | DataWorks environment or API. Downloading is anticipated: "If you extract Data from the Tools (e.g., by downloading to your systems)" (§3) | **within** |

**Why it matters:** without raw data there is no replication, no cross-platform comparison and no linking with other sources. AWO: a clean room "can render projects obsolete" when each export is reviewed.

### 4.3 Use restrictions

**Benchmark:** Art. 40(12): research that contributes to understanding systemic risks under Art. 34(1). Model 6.1: use "for purposes reasonably related to the Research Project … including … verification and replication". Restrictions on research critical of the platform are not justified (AWO).

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Approved topics only (III.3b). No use that is "misleading, defamatory, … disparaging, obscene or otherwise objectionable" (III.2) | **beyond** (AWO: vague, open to arbitrary enforcement) |
| YouTube | Approved topics or "reasonably related" (Program ToS 7.b). "Do not aggregate API Data" and no use "to gain insights into YouTube's usage, revenue, or any other aspects of YouTube's business" (Developer Policies III.E.2). Derived metrics are allowed (Program ToS 5.a) | **beyond**: III.E.2 hits systemic-risk research on the use of the service (AWO) |
| X | Only "to the extent necessary for X to comply with its obligations under the DSA" (III.H). **No training or fine-tuning of "a foundation or frontier model"** (III.A(k)). No monitoring of "sensitive events (including … protests, rallies …)" and no profiling on sensitive categories, including content about crimes (XIV.B) | **beyond** (AWO: vague, catches classification and illegal-content research, may exclude LLM methods) |
| Google | Approved Research only. No product development, private interest or personal use. **No "discussing the data of individuals who are not public figures, or the non-public data of public figures"** (AUP 3.a–b) | **beyond**: read literally, this excludes analysis of ordinary users' public content |
| Meta | Approved Purpose. **No combining Meta Data "with any other data"** unless allowed. No text and data mining of the tools. No benchmarking. No patents (5.b) | **beyond** |
| LinkedIn | Only the specified project. **No AI training** (3.1.i). No political campaigns. Nothing "not in [Members'] best interests" (3.1.e). No combining individual personal data with other personal data. No deriving sensitive information such as political opinions (3.2) | **beyond** |
| AliExpress | Art. 34(1)/35 research "unless otherwise agreed". No commercial or personal use, nothing "harmful to AliExpress or its users" (§7) | **unclear**: the purpose matches the DSA, the "harmful" test is vague |

**Why it matters:** approved topics prevent following emerging risks (AWO). Bans on AI training and aggregation affect common methods: classifiers, topic models, prevalence estimates.

### 4.4 Monitoring, suspension, termination

**Benchmark:** model 10.2: the platform may see compliance records only "where the Platform has reasonable grounds to suspect non-compliance". Model 17.3–17.4: notice, a **7-day cure period**, and termination only on closed grounds (the Art. 40(8) conditions are no longer met, or a material breach). AWO: researchers suggest an independent assessment before suspension.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Monitoring and audit "at any time and without notice" (III.6). Termination "at any time subject to our legal obligations" (X) | **beyond** (AWO: "legal obligations" helps, but is hard to rely on in practice) |
| YouTube | Monitoring and audit without notice (API ToS 9). Termination at any time, "no obligation" to give notice (24.2) | **beyond** (AWO: "the most extreme form") |
| X | Audit at most once a year, with a 2-year lookback (VIII). **Termination "for any reason at X's sole discretion"** (VII.I) | **beyond** |
| Google | AUP: suspension or termination on violation (preamble). APIs ToS: monitoring of API use, termination "for any reason and at any time" (3.a, 8.a). Maps: monitoring of queries (form G38) | **beyond** |
| Meta | **"May terminate these Terms at any time and for any or no reason"** (12.a). Regular compliance checks and third-party security assessments on request (DPA 2.3, 3.1.b) | **beyond** |
| LinkedIn | Review of projects at any time (LRT 2.3). Either party may terminate for convenience **with 30 days' notice** (6.2). The API Terms of Use let LinkedIn terminate "at any time and for any reason" (11.3); the research terms prevail where they conflict (LRT 1.3) | **unclear** |
| AliExpress | Suspension for uses beyond the stated purpose (§6). Revocation for non-compliance (§10). "Reasonable assistance" with monitoring (§2) | **within**, though without a cure period |

### 4.5 Rates and quotas

**Benchmark:** the DSA sets no quotas, but Art. 40(5) requires "proportionate conditions". Model 5.4.1: a volume "which enables the Research Project to be carried out", limited only where necessary for the platform's systems, with an agreed minimum. AWO: an example is ~130 followers/day on TikTok, which makes network research impossible. **Commission (X decision, recital 594(c)):** access to "the volumes of data that are necessary and proportionate", by **publishing the default quotas** and assessing extensions swiftly.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Quota "determined by TikTok at its sole discretion", adjustable at any time. "Reasonable request volume" as TikTok decides (III.2, III.3a) | **beyond** (AWO) |
| YouTube | "Sufficient API quota" on request "with sufficient justification" (Program ToS 5.b). Quota at YouTube's discretion (API ToS) | **unclear** |
| X | Rate limits. X may require a higher access tier (III.D, III.J). The Commission found its quotas and durations insufficient (decision 6.3.2.3) | **beyond** (Commission) |
| Google | Search: 1,000 queries/day per project (programme page). Limits given after admission (AUP 3.e) | **unclear** |
| Meta | Not in the Terms (documentation: up to 100,000 results per request) | – |
| LinkedIn | Not "more Research Data than you need" (3.1.c). Limits per documentation | **unclear** |
| AliExpress | None in the terms | – |

### 4.6 Scraping

**Benchmark:** model 5.6: "Nothing in this Agreement prevents the Researcher(s) from accessing data that is publicly accessible … via automated means such as data scraping". AliExpress's commitments made binding by the Commission include allowing scraping by Art. 40(12) researchers. AWO: putting scraping bans in access terms binds researchers who would otherwise not be bound, and forces a choice between the programme and independent scraping. **Commission (X decision, recitals 359–363, 594(d)):** a platform must "refrain from prohibiting Qualified Researchers from independently accessing" public data, "including by means of data scraping" (with reference to recital 98 DSA). A contractual ban, including in the terms of service, breaches Art. 40(12). Independent access is needed, for example, to study recommender systems and to audit the data an API delivers.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | "No use of scraping or other technical or manual techniques for extraction of content" (III.1) | **beyond** (AWO: rules out verification; reportedly not enforced) |
| YouTube | Do not "scrape YouTube Applications or Google Applications, or obtain scraped YouTube data" (Developer Policies III.E.6) | **beyond** |
| X | None in the Developer Agreement or Policy, but X's **Terms of Service §4** (effective 9 Oct 2026) forbid "crawling or scraping the Services in any form, for any purpose" without written consent, with **liquidated damages of €15,000 per 1,000,000 posts** a day (§5, EU version). The Commission found the ban breaches Art. 40(12); X has committed to change its terms (action plan, July 2026), but the October 2026 version hasn't | **beyond** (Commission), until X changes its terms |
| Google | Play/Shopping: access **is** scraping, from a declared IP and product token (form G39–G42). APIs ToS: no scraping of API content (5.e), relevant for Search | **within** |
| Meta | No crawling, scraping or text and data mining "on any Research Tool" (5.b.vi). The platform itself is not mentioned | **unclear** |
| LinkedIn | Do not "use any other LinkedIn tool, application programming interface, or any other data from the LinkedIn Services in connection with your Research Project" (3.1.d) | **beyond**: excludes scraped and other LinkedIn data from the project |
| AliExpress | None. Scraping is allowed under the commitments | **within** |

### 4.7 Onward sharing, replication, regulators

**Benchmark:** model 8.1: sharing for verification and replication when the recipient makes the same representations and deletes afterwards. Model 8.2: sharing with DSCs and the Commission is always allowed.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | No disclosure of "any TikTok Research Data – or any data derived or aggregated from" it, except as required by a court, regulator or law (IV) | **beyond** (AWO: "the most absolute") |
| YouTube | No disclosure of Program Data to any third party, except as required by law, with notice (7.a) | **beyond**: no replication sharing |
| X | Only persons named in the application. **The DSC and others permitted by the DSA are allowed** (III.H) | **beyond**: no replication, but a good regulator carve-out |
| Google | Only Authorised Persons (the researchers, their institution and its staff), or as required by law (AUP 3.c) | **beyond** |
| Meta | No sharing of data or access, "including any other researcher, collaborator, or partner" (6.c). Outputs may go to other scholars (5.c) | **beyond** |
| LinkedIn | No raw data to third parties, only Research Work Product. No individual personal data in outputs (3.1.b, 3.2.d) | **beyond** |
| AliExpress | No disclosure "except as allowed under the DSA or required by other applicable law" (§9) | **within** |

### 4.8 Data management: refresh, retention, security

**Benchmark:** GDPR Art. 5(1)(e) and 32: storage limited to what's needed, and security appropriate to the risk. Model 7.1 and Annex IB: security proportionate to the project; refresh and retention agreed per project, "reasonable in light of (1) data protection requirements and (2) accuracy and usefulness". A DPIA is required only for high-risk processing (GDPR Art. 35).

| Platform | Clause | Rating |
|---|---|---|
| TikTok | **Refresh every 30 days and delete data no longer available** (III.3e). Schedule C security "consistent with the highest industry standards", including 24×7 network monitoring, data-centre climate control and redundant power. The Compliance Certification states that **a DPIA was done** and the DPO consulted | **beyond** (AWO) |
| YouTube | **Refresh every 30 days** until the data is frozen for the final analysis (Program ToS 7.c). Store non-authorised data at most 30 days (Developer Policies III.E.4). "Reasonable and appropriate" security | **beyond**: rules out longitudinal research (AWO) |
| X | Delete or modify content **within 24 hours** of a request by X or a user (IV.B) | **beyond** (AWO: implies constant monitoring) |
| Google | A written privacy policy, documented controls appropriate to the risk, a **documented retention plan, max. 2 years** or 30 days after leaving (AUP 3.f–g). **Search: max. 1 year** (Search Terms I) | **unclear**: plan and controls fit the GDPR, fixed caps may cut long projects |
| Meta | Delete when no longer needed, at the end, or **on Meta's request** (6.d). Store separately (6.b). Industry-standard security programme; third-party assessments on request (DPA 3.1) | **unclear** |
| LinkedIn | Store individual personal data **≤ 24 hours**, other data ≤ 1 year. **Delete within 10 days** on LinkedIn's "reasonable written request" (4.1–4.2) | **beyond** |
| AliExpress | Delete when no longer needed. **May keep data as documentation of the research**, with security maintained. Minimum security: authentication, passwords, logging, encryption (§3) | **within** |

### 4.9 Procedural duties

**Benchmark:** model 3: material changes go through an amended request. Model 10.1: keep records of compliance.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Report changes and resubmit the application for re-approval (II). **Authority requests for the data: refer them to TikTok and don't answer until TikTok authorises it** (Sch. A-1.3). Report illegal content you find, unless you're a vetted researcher (III.3d) | **beyond** |
| YouTube | Report changes of affiliation; disclose conflicts of interest and third parties with an interest (4.d, 6.g) | **within** |
| X | Report security breaches (III.G) | – |
| Google | Report local laws that undermine the AUP (3.f.iii) | **within** |
| Meta | Report changes, conflicts of interest, reconfirm eligibility (3.c, 5.a). **Authority investigations or requests within 2 days** (6.g). Incidents without delay (DPA 3.2) | **unclear** |
| LinkedIn | Report changes promptly (2.2) | **within** |
| AliExpress | Notify before disclosures required by law (§6, §9) | **within** |

### 4.10 Publication

**Benchmark:** neither Art. 40(12) nor the GDPR requires pre-publication review (AWO). Model 9.1: reasonable efforts to send a copy 7 days before. Model 9.2: "no editorial discretion or input". Model 9.3: the platform may be named as the source. Model 9.4: the platform "may not use or publish any Research Output … without the Researcher(s)'s express, prior written permission".

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Copy 7 days before, "**primarily** to identify any user private Personal Data" (III.3f). Mandatory attribution. **Free, unlimited licence including marketing** (III.3h). No brand use without approval (III.3g) | **beyond** (AWO: "primarily" leaves scrutiny open) |
| YouTube | 7-day courtesy copy, "no editorial discretion or input" (6.d). **Free, unlimited use including marketing excerpts** (6.c) | **beyond**, for the licence |
| X | **No public disclosure of research "concerning … behaviors or content which violate X policies" without permission** (Developer Policy) | **beyond** |
| Google | No review, no licence. Technical limits "will at no time prohibit the publication of findings and methodology" (AUP 3.e) | **within** |
| Meta | A notice "upon publishing" (efforts). Attribution per Meta's citation guide. No confidential or personal data in outputs. **The researcher owns the outputs** (2.q, 5.c). But no public comment "concerning Meta … regarding these Terms" (8) | **within**; the publicity clause is unclear |
| LinkedIn | Courtesy copy 5 business days before. **Perpetual, irrevocable, sublicensable licence to use, adapt and publish** your work product (5.1). LinkedIn may disclose information about your project and need not keep it confidential (7.4). Publicity needs approval (7.3) | **beyond** (AWO) |
| AliExpress | Draft **encouraged**, not required (§5). Credit with the last access date. Perpetual, royalty-free, sublicensable licence "exclusively for the purpose of ensuring its compliance with the DSA" (§4) | **unclear** |

### 4.11 Indemnity and liability

**Benchmark:** model 15.2: each party is liable for its own intentional or negligent breach, mutually capped at **€100,000**. AWO: indemnities from "wide, indirect causes of action" and unlimited liability are the main risk, especially for researchers with thin institutional backing; platforms have sued researchers before.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | **Indemnity for any third-party claim arising from your use or "the Research", not limited** (VI). The Research Appendix adds an unlimited indemnity (§6, if still incorporated). TikTok excludes its own liability (VII) | **beyond** |
| YouTube | Indemnity (API ToS 21). YouTube's liability capped at US$1,000 or six months' fees (20) | **beyond** |
| X | Indemnity (X). **X's liability capped at US$50** (XI). Claims within 1 year; no class actions. The Terms of Service add liquidated damages for heavy access (above) | **beyond** |
| Google | Indemnity "if you are a business" (APIs ToS). Google's liability limited to six months' fees: nothing for a free programme (APIs ToS 9) | **beyond** |
| Meta | Indemnity (9). Mutual cap of US$1M, **except for data protection, confidentiality, indemnity and compliance-with-laws breaches** (10) | **beyond** |
| LinkedIn | None in the Research Tools terms, which is why AWO calls LinkedIn the exception. But the **API Terms of Use**, into which they are incorporated, require you to **indemnify LinkedIn** for third-party claims "relating to" your use of the APIs or content (12.4), and LRT 1.3 doesn't exclude that section. LinkedIn's liability is capped at **US$10,000** (12.3) | **beyond** |
| AliExpress | No indemnity by the researcher. AliExpress excludes its own liability (§11) | **unclear**: one-sided, but no indemnity |

### 4.12 Changes to the terms

**Benchmark:** model 24: variations only in writing, signed by both parties.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | 30 days' notice of material changes. Continued use means acceptance (X) | **unclear** |
| YouTube | "At any time, with or without notice" (Program ToS 3) | **beyond** |
| X | Posted or notified. Continued use means acceptance | **unclear** |
| Google | AUP "at any time, with or without notice" (2). APIs ToS: 30 days, or immediately for legal reasons (10.a) | **beyond** |
| Meta | "At any time with or without notice" (13.d). DPA: 30 days (4.3) | **beyond** |
| LinkedIn | API Terms of Use: LinkedIn may "modify, supplement, or replace any provisions", effective on posting; if you disagree, you can terminate (10.2) | **beyond** |
| AliExpress | At any time, with notice. Continued use means acceptance (§11) | **unclear** |

### 4.13 Governing law and venue

**Benchmark:** model: the law and courts of the researcher's residence or registration. For an EU researcher, US law and venue mean costly, foreign litigation.

| Platform | Clause | Rating |
|---|---|---|
| TikTok | Depends on where the "Customer is incorporated"; a Singapore-arbitration clause copied from consumer terms (X) | **unclear** |
| YouTube | California law, Santa Clara County courts (API ToS 25.11) | **beyond** |
| X | EU/EEA/UK residents: Irish law and courts. X may sue in your home courts (XIII) | **unclear**: EU, but not your jurisdiction |
| Google | California, Santa Clara County (APIs ToS; GCP 14.12) | **beyond** |
| Meta | California, San Mateo County (13.a) | **beyond** |
| LinkedIn | EU residents: Irish law, Dublin courts. Others: California law, Santa Clara County. LinkedIn may seek injunctions anywhere (API ToU 13.1) | **unclear**: EU, but not your jurisdiction |
| AliExpress | Not stated | **unclear** |

### 4.14 Costs, personal accounts and the opt-ins on the form

Not covered by AWO: what applicants tick, pay or hand over when applying.

| Platform | What the form or terms require | Rating |
|---|---|---|
| TikTok | Agreement and certification **on behalf of the institution** (T44, T45). Consent to verification by Percent, recorded as required for everyone, though meant for non-academic NGOs (T47) | **beyond** |
| Google | Maps: a GCP project on **your own Google account**; use outside it is **billed** (G37–G38). Play/Shopping: a declared IP and product token. Search: team details can't be changed later (G36) | **beyond** |
| X | Access tiers (Agreement III.J). The Commission found that charging Art. 40(12) researchers infringes the DSA and ordered **free-of-charge** API access (decision 6.5.2.3, 594(b)); X committed to it | **beyond** (Commission), until implemented |
| Meta | Your **own personal Facebook profile** (M28). **Marketing consent, recorded as required** (M29); a required marketing consent is not "freely given" (GDPR Art. 7(4)) | **unclear**: check M29 on the live form |
| AliExpress | **One checkbox** for the truthfulness declaration, the terms and a privacy consent (AE39) | **unclear** |
| SHEIN | Consent deemed given by submitting (SH1) | – |

---

## 5. Platform notes

Parties, documents and their order, and the form questions. The substance is in section 4.

- **TikTok:**
  - Research Tools Terms (effective 22 Jan 2026), with TikTok Technology Ltd (Ireland) for EEA residents. They incorporate the TikTok Terms of Service, Privacy Policy and Community Guidelines.
  - Schedule C holds the security measures. Schedule D covers vetted researchers (Art. 40(4)): relief from storage and refresh rules where they would hinder the research. **None of that relief applies to Art. 40(12).**
  - The form adds the Compliance Certification (T45), the Global Data Sharing Research Security Measures (T46) and Percent's terms (T47).
  - The current Research Terms no longer reference the Global Data Sharing Research Appendix or the Developer terms that AWO analysed.
- **YouTube:** Program Terms (11 Jul 2022) prevail over the API Services Terms and Developer Policies (Program ToS 2). Form: Y30–Y34.
- **X:** Developer Agreement and Developer Policy. The DSA clause (III.H) prevails "notwithstanding anything to the contrary". Form: X11. The commercial-use terms AWO cites now return 404.
- **Google:**
  - The Researcher Program AUP covers all services.
  - Search adds, in order of precedence: the Search-Specific Terms (8 Aug 2023), the AUP, the SRR API documentation and the Google APIs ToS (9 Nov 2021).
  - Maps adds the GCP Terms; Play and Shopping add the consumer Google Play ToS.
  - Form: G36–G38, G43, G48.
- **Meta:**
  - Research Tools Terms (8 Dec 2025) with Meta Platforms, Inc. and Meta Platforms Ireland. They incorporate the Global Data Protection Addendum (20 Mar 2026; for EU personal data, its European Region Terms), the Meta Terms of Service and the Import & Export Policy.
  - Downloading in the UI needs approval by CASD and an extra agreement (MCL documentation).
  - Form: M25, M26, M28, M29.
- **LinkedIn:** Additional Terms for the LinkedIn Research Tools Program (21 Aug 2023), incorporated into the LinkedIn API Terms of Use (revised 13 Dec 2022), which control where the research terms are silent. LRT 1.3 lists the API sections that don't apply to research: among them the API licence, aggregation bans and some suspension grounds, but not the indemnity, liability cap or governing law. Its DSA application has no legal question recorded.
- **AliExpress:** Researcher's Data Access and Use Terms (7 Mar 2025), with Alibaba.com Singapore E-Commerce Pte. Ltd., covering all Art. 40 access. Privacy Policy: same controller; data shared within the Alibaba group, including Alibaba.com China Ltd for risk control. Form: AE39.
- **SHEIN:** Privacy Notice; controller Infinite Styles Services Co., Ltd (Ireland). Form: SH1.
- **Booking.com:** form B3 only.
- **DSA Access Portal (Art. 40(4)):** purpose commitment (AP49) and accuracy declaration (AP52). The conditions come with the DSC's Reasoned Request.

---

## 6. Gaps and open questions

- **Documents not available:**
  - Meta's Import & Export Policy, which decides what leaves the clean room;
  - Percent's terms and privacy policy;
  - X's commercial-use terms (404).
- **Unconfirmed links between forms and documents:**
  - Which document TikTok's T46 links: the Research Appendix's Schedule C or the Research Terms' Schedule C.
  - Whether TikTok still incorporates the Developer terms for Research API access.

  formwatch's capture of the forms' links will settle both.
- **X's implementation of its action plan** (accepted 15 July 2026, six months): on 3 December 2026 neither the Developer Agreement nor the Terms of Service (effective 9 Oct 2026, scraping ban in §4) had changed on the points the Commission named. formwatch archives the Agreement and Policy every day; the Terms of Service should be watched too (add `https://x.com/en/tos` to formwatch's `extra_documents` for X). The Commission's page shows the next step.
- **Meta and TikTok:** the preliminary findings of 24 October 2025 may lead to non-compliance decisions; their ratings would then rest on those decisions.
- **Mapping data to check against the live forms:** Meta M29 `required`; TikTok T47 (no condition for non-academic not-for-profit applicants); SHEIN SH1 `required`.
- **Where this differs from AWO:**
  - Meta: AWO analysed the ICPSR Restricted Data Use Agreement (PhD requirement, annual IRB reports, disclosure review by ICPSR). Meta's current Research Tools Terms have none of these, but add the ban on combining data, personal-only access and uncapped liability for data breaches.
  - TikTok: AWO cites a separate Research Appendix and the Developer ToS. The January 2026 Research Terms fold the privacy rules into section III.4 and no longer reference them.

---

## 7. For idat

- **Legal step:** show each selected platform's box from [section 1](#1-before-you-apply-per-platform) and its documents, with links. Use help cards:
  - *Requirement*: institution signatory (TikTok, Google AUP); DPIA and DPO before applying (TikTok certification); personal Facebook profile (Meta);
  - *Common pitfall*: Cloud billing (Google Maps); US$50 cap, topic ban, 24-hour deletion and €15,000-per-million-posts damages for scraping (X); 30-day refresh (TikTok, YouTube); 24-hour storage (LinkedIn); the clean room and no data linking (Meta); no discussion of non-public figures (Google).
- **Never prefill or carry over a legal consent across platforms.** Every opt-in is platform-specific, even though `legal-consent` is one MAIN question. Show bundled consents (AE39, M29) as separate items.
- **Documents the application can prepare once and reuse:** a data management and retention plan, a privacy notice for the research data, a documented security concept and a DPIA. Google requires the first three and TikTok's certification the DPIA; Meta and AliExpress ask for proof of security on request. These fit the `tom-*` and data-management questions.
- **After approval:** refresh and deletion cycles, notice periods before publication, change and authority reporting, attribution. This could become a per-platform checklist once access is granted.
- **Negotiation:** the model agreement's clauses (cited in section 4) give researchers wording to propose. idat could offer them next to the platform's own terms.

---

## Sources

All in `mappings/legal/`. Platform documents are listed with their status in `legal_documents` in `ground_truth.json`.

| Document | Version / date | Retrieved | File |
|---|---|---|---|
| AWO for Mozilla: *Towards Fairer Terms for Data Access under Art. 40(12) DSA* | 2025 | 2026-12-03 | `awo-fairer-terms-report.txt` (.pdf) |
| AWO model Research Data Sharing Agreement | 2025 | 2026-12-03 | `awo-model-research-dsa.txt` (.docx) |
| TikTok Research Tools Terms of Service (incl. Schedules A–E) | effective 22 Jan 2026 | 2026-11-26 | `tiktok-research-terms.txt` |
| TikTok Compliance Certification | – | 2026-12-03 | `tiktok-compliance-certification.txt` |
| TikTok Global Data Sharing Research Appendix | – | 2026-12-03 | `tiktok-research-appendix.txt` |
| TikTok Developer ToS; Developer Data Sharing Agreement | – | 2026-12-03 | `tiktok-developer-terms.txt`, `tiktok-developer-data-sharing.txt` |
| YouTube Researcher Program Terms | 11 Jul 2022 | 2026-11-26 | `youtube-researcher-terms.txt` |
| YouTube API Services Terms; Developer Policies | – | 2026-11-26 | `youtube-api-terms.txt`, `youtube-developer-policies.txt` |
| X Developer Agreement; Developer Policy | – | 2026-12-03 (formwatch) | `x-developer-agreement.txt`, `x-developer-policy.txt` (.pdf) |
| X Terms of Service (Texas and EU/EEA/UK versions) | effective 9 Oct 2026 | 2026-12-03 | `x-tos.txt` (.pdf) |
| Google Researcher Program AUP | undated | 2026-12-03 | `google-researcher-aup.txt` (.pdf) |
| Google Search-Specific Researcher Program Terms | 8 Aug 2023 | 2026-12-03 | `google-search-researcher-terms.txt` (.pdf) |
| Google APIs Terms of Service | 9 Nov 2021 | 2026-12-03 | `google-apis-terms.txt` (.pdf) |
| Google Cloud Platform Terms; Google Play ToS; Google Privacy Policy | – | 2026-11-26 | `google-cloud-terms.txt`, `google-play-terms.txt`, `google-privacy.txt` |
| Meta Research Tools Terms | 8 Dec 2025 | 2026-12-03 | `meta-research-tools-terms.txt` (.pdf) |
| Meta Global Data Protection Addendum (German) | 20 Mar 2026 | 2026-12-03 | `meta-dpa.txt` (.pdf) |
| Meta Content Library documentation; Terms; Privacy Policy (German) | – | 2026-12-03 | `meta-mcl-docs.txt`, `meta-terms.txt`, `meta-privacy.txt` |
| LinkedIn Research Tools Program Terms | 21 Aug 2023 | 2026-12-03 | `linkedin-research-terms.txt` |
| LinkedIn API Terms of Use | revised 13 Dec 2022 | 2026-12-03 | `linkedin-api-tou.txt` (.pdf) |
| AliExpress Researcher's Data Access and Use Terms | 7 Mar 2025 | 2026-12-03 | `aliexpress-researcher-terms.txt` (.pdf) |
| European Commission: non-compliance decision on X (Cases DSA.100101–100103), €120 million fine | 5 Dec 2025 | 2026-12-03 | `ec/ec-2025-12-05-x-fine-decision.txt` (.pdf) |
| European Commission: press release, X's action plan accepted | 16 Jul 2026 | 2026-12-03 | `ec/ec-2026-07-15-x-action-plan-press-release.txt` |
| European Commission: press release, preliminary findings on TikTok and Meta (data access) | 24 Oct 2025 | 2026-12-03 | `ec/ec-2025-10-24-multi-preliminary-findings-press-release.txt` |
| European Commission: AliExpress commitments made binding | 18 Jun 2025 | 2026-12-03 | `ec/ec-2025-06-18-aliexpress-commitments-commitments.txt`, `…-decision.txt` (.pdf) |
| All other Commission enforcement documents (111, from its list of designated VLOPs/VLOSEs) | 2023–2026 | 2026-12-03 | `ec/`, listed in `ec_documents` in `ground_truth.json` |
| AliExpress Privacy Policy; SHEIN Privacy Notice | – | 2026-11-26 / 12-03 | `aliexpress-privacy.txt`, `shein-privacy.txt` |
