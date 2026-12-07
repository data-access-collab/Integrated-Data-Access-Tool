# Ground-truth mapping: MAIN questions ↔ platform questions

`ground_truth.json` is the single source of truth for:

- the generic **MAIN questions** a researcher answers once,
- the **operations** that turn MAIN answers into a platform answer,
- every **platform form question** and how it is resolved.

idat's runtime files (`idat/dsa40_form_handler/fixtures/vlopses/<slug>.json`) and seed data are generated from it.

```
Forms_combined_*.xlsx ──import_workbook.py──▶ ground_truth.json ◀──▶ editor (serve.py)
                                                   │
                                           export_idat.py
                                                   ▼
                     mappings/export/ (vlopses/*.json, seed/, orda/, report.md)
                                                   │ --install
                                                   ▼
                     idat/dsa40_form_handler/fixtures/vlopses/*.json
```

All tools use the Python standard library only. You don't need Docker, uv or npm.

## Two routes

- **Art. 40(12) platform forms (route `art40-12`).** Every platform sheet is a public-data application on the platform's own form, and these are what idat is built for. The mapper's main job is to show which platform asks what, at which level of detail, and how that relates to the MAIN questions, so researchers answer once.
- **The DSA Data Access Portal (route `art40-4`).** It is the one form for Art. 40(4)–(11) applications. It draws on similar information but is kept apart:
  - It sits right of an amber line in the matrices and under its own heading in the platform list.
  - It is excluded from the "what to ask researchers" list and from idat's platform fixtures.
  - The editor hides it unless **Art. 40(4)** is ticked in the top bar (remembered per browser). Hidden, it is left out of the matrices, the platform list, usage counts and Issues. Errors that block saving still cover it.
  - Its questions show the items of the *Preparing Data Access Requests under Art. 40(4) DSA* checklist (v0.3) that their MAIN questions link to. The checklist lives in `ground_truth.json` under `checklists`; its labels are short paraphrases, and the document has the full text.

## Granularity

Platforms ask the same thing at different levels of detail. Take data security: most platforms ask one broad TOM question, while Apple asks about privacy of others and about security arrangements separately, and Google asks for a checklist of measures. The mapper models this in two ways:

- **MAIN hierarchy.** A MAIN question can have a broader parent, e.g. `tom-measures` › `tom-security` › `tom-general`. A broader answer can be composed from the narrower answers.
- **Relation of each platform question** to its MAIN source(s), one of:
  - *same level*,
  - *broader (composed)*: several MAIN answers are combined,
  - *more detailed*: the platform asks more than the MAIN question covers, which makes it a candidate for a new, finer MAIN question.

A MAIN question's **Granularity** card shows its broader and narrower questions; a platform question's relation is set in its row on the Platforms page. (The Granularity and Overview tabs were removed on 2026-12-03.)

Suggested so far, all marked for review:

- **Parents** for TOM, funding, requested data, research summary and email.
- **Three finer TOM questions** (`tom-privacy-others`, `tom-security`, `tom-measures`), with Apple A13/A19 and Google G31 remapped to them.
- **Checklist links** on 30 MAIN questions.
- **Flags** (notes starting with `CHECK`) where a mapping looks wrong: Temu TU25/TU26 and Shein SH13 ask about the access period but are mapped to storage dates, and `data-personal` repeats the text of `data-requested-U18`.

## Lists and composite answers

Some MAIN questions are answered with a **list**, one entry per collaborator (`collab-list`) or per funding source (`funding-sources`). In the wizard (Figma 03.7, *Form / Item Block*) each entry is a fold (*Form / Item Row*) headed by its number, its name (“2 Jonas Berg”) and its status (✓ Complete, “4 of 5 answered”, “1 to fix”), laid out like a page inside, with an “Add researcher” button and a limit hint below (“3 of 9 researchers · Google Search accepts at most 9.”). With one entry its action is “Clear this researcher”, else “Remove this researcher”. The review page shows the entries in *Review / Item List*.

**Terms.** An **entry** is one researcher or funding source (Figma's *Item*). Its questions are the list's **entry questions** (Figma: the item's questions). The data keeps the older word: `items` and `item_of` mean entry questions.

- **The list question** has `input_type: "list"` and a `card`, the Item Block: `{"name_from": [entry question keys], "noun": "researcher", "add_label": "Add researcher", "description", "min", "max", "questions": [{"key", "width"}]}`. `name_from` names the entry questions whose answers make an entry's name (first and last name; the funding source's name); `noun` words the limit hint and “Remove this researcher”. The card's questions are the entry questions, in order, with their width on the 6-column grid (as on a wizard page). They are ordinary MAIN questions (type, options, limits, help, `show_when`); a `show_when` on another entry question of the same list applies inside the entry.
- **Entry questions are not placed in the flow:** the list question is placed, and its Item Block asks them. Validation rejects an entry question placed on a page.
- **A platform question mapped to a list** has one `list` object: `{"key": "collab-list", "items": [entry question keys] | null, "mode": "joined" | "per-item", "min", "max"}`.
  - `items` are the entry questions it takes from each entry; `null` means not decided yet, `[]` that it needs none (it only asks whether there are entries).
  - `mode`: `joined` when one field takes all entries (Booking B11), `per-item` when the form repeats its question per entry (Google G44, G45).
  - `max` caps the entries the form takes; the lowest one is the limit hint's platform. The Issues view warns when the card allows more.
- **Mapped to entry questions directly:** some forms ask for one detail of all entries, e.g. Google G24a–c or LinkedIn L16 (`funding-source-name`). Such a question has the entry question in `src` and no `list`: the answers of all entries are combined.
- **People and organisations:** `link_people: true` on `collab-list` records that an entry can be a linked idat user (with one of their affiliations) or a typed-in person. `like` on an entry question names the applicant's question it mirrors (`collab-email` like `email-inst`): for a linked user it is filled the way that question is prefilled for the applicant (`email-inst` ← `profile.email_inst`). The editor shows this chain per entry question and Issues lists those whose chain breaks. `link_by` on the list names the entry question whose answer finds a registered idat user: `collab-email` (the institutional e-mail), asked first in the Item Block so the rest of the entry can be filled from that account.
- **Composite answers** (several parts of *one* answer) are **narrower questions** (`parent`), not entry questions: `research-summary`, `tom-general` (with `tom-data-storage` below it) and `credentials`. A platform question asking for a few parts is mapped to those parts (operation `make-report`, relation coarser).
- **In the editor:**
  - The MAIN questions sidebar lists a list's entry questions under it (▪); it opens on the list or one of its entry questions, or when the filter matches one.
  - The list question's page has the **Item Block** (entry name, noun, button, min/max entries, entry questions in order with width, a preview with the statuses and limit hint of Figma's Item Block, "Entries can be linked idat users", "+ entry question") and **Who needs which entry question**: entry questions × platform questions, a click toggles a cell.
  - An entry question's page has a breadcrumb (`collab-list › collab-email · entry question 4 of 7`, ← →), who needs it and its `like` chain.
  - A platform question that takes from a composite (`tom-general`, `research-summary` …) has a **Parts** row per composite: *whole answer* or only the ticked narrower questions. It rewrites `src` (ticking `tom-security` replaces `tom-general`; unticking the last part brings `tom-general` back), so nothing else is stored. It is folded unless the composite is taken whole. “add MAIN key…” suggests the parts first; adding a part of a source narrows it, adding a broader question replaces its parts.
  - A platform question mapped to a list has one **List** row (mode, min, max) and its **Entry questions** toggles, "not decided" and "needs none".
- **Export:** `granularity.json` has `card`, `items`, `link_people` on lists, `item_of`, `like` and `prefill_via_like` on items, and per platform question `list` (plus the older `fields`, `max_items`, `per_item`). `profile.json` has per list the like chain of each entry question. `report.md` has "Entities and relations" (an ER diagram for idat's developers) and a section per list. idat's fixtures seed a list as text: idat has no repeating input type yet.

`tools/lists_v2.py` (2026-12-03; backup `.backups/ground_truth.before-lists-v2.json`) turned `items` into the card, `fields`/`per_item`/`max_items` into `list`, and the five funding questions whose items were `[]` (never decided: Pinterest P17, Shein SH9, Snap S6, TikTok T16, YouTube Y18) into `null` with a CHECK note. It also moved the organisation fields into their own profile scope (below).

`tools/item_questions.py` converted the old attributes (`fields` on MAIN questions; backup `.backups/ground_truth.before-item-questions.json`). It made the following changes:
- **collab-list:** seven new item questions (`collab-first-name` … `collab-discipline`, drafts).
- **funding-sources:** its former attributes become items, plus `funding-eu` and `funding-country`. They are now asked in its block.
- **Composites:** the parts of the composites became narrower questions, and the platform picks became sources.

`funding-moreInfo` is still a narrower question of `funding-sources` (an item or not?).

## Use the editor

```sh
just mapping-editor          # or: python3 mappings/editor/serve.py
```

It opens http://127.0.0.1:8765, which listens on localhost only, at **MAIN questions**. The views:

- **Platforms**: each form question in form order. The sidebar shows two counts per form. **Mapping** (reviewed / questions idat handles) leaves out questions answered *on the platform*; a question set to *not needed* counts as done without the Reviewed tick (also for the *to do* filter). Those are the **handover** (↗ complete / total): one is complete when it has its items (consents …), every item that cites documents has its clauses (passages), and it is reviewed. The line under the platform's progress bar breaks this down and links to the handover preview.
  For each question you set:
  - the **resolution**:
    - *Mapped*: derived from MAIN answers.
    - *Platform-specific*: answered for this platform only.
    - *Not needed*: for example a verification code.
    - *Open*: no decision yet.
    - *On the platform*: a consent or agreement the researcher gives on the platform's own form; idat explains it (see **Consent stays on the platform**).
  - the MAIN sources. Their order matters for joins: use ‹ to move one left.
  - the operation, the display conditions (**Shown if**, all must hold): `==`, `!=`, *is one of* / *is none of* (a list of values), *includes* / *doesn't include* (one option of a multi-select answer), *is answered* / *is empty*. A question with options offers them as a picker. **+ condition** fills in the next part of the workbook condition it can read (`G23 includes 'Government agencies'`, `TU7==University; NGO` → *is one of*). The operators are idat's `Operator` (`dsa40_form_handler/schema.py`) and `CONDITION_OPS` in `tools/gt.py`, a note, and *Reviewed*.
  - **Translation** (operation `map-options`): our options → the platform's, one row per option of the MAIN source, plus *anything else* (`"*"`, e.g. every non-EEA country for Google G10) and *add a value…* for sources without options; *(leave out)* drops an item. An answer without translation fails on that question only. **Value** (operation `set-value`): the text the question always gets (Google G2). Issues lists what is missing; the export leaves such questions out.
  - Operations on list entries take the entry questions the platform question needs (**Entry questions** of its list) as `item_fields`: Google G44 the same-organisation collaborators' names, G45 their emails. G24a/b take Google G23's translation of the funding types, so they always agree with G23.
  - Input type `amount` (MAIN `funding-amount`): a number only, checked and normalised by idat's `AmountField`; its currency is `funding-currency` beside it, EUR first and so preselected.
  - **Provider and platforms** (top of the platform view): a form can cover several designated platforms of one provider, which are what researchers choose in idat. Google's form covers Google Maps, Play, Search and Shopping; G1 is its **service question**, so each chosen platform is its own application on the form, with G1 answered for it. YouTube has its own form (provider Google); the YouTube-only questions on Google's form were removed on 2026-12-02. Meta's form covers Facebook and Instagram without a service question: one application for both. On a form with several platforms, **Asked for** on a question limits it to some of them (`services`; absent = all). The sidebar shows each form's provider and platforms. `python3 mappings/tools/providers.py` set this up on 2026-12-02.
  - **Platform in idat** (top of the platform view, Art. 40(12) forms): idat's record of the form (`Vlopse`), exported to `seed/vlopses.json`. *Operator* is the legal entity running the platform, *Type* its group in idat's platform picker, *Logo* a name from idat's `idat/assets/icons/allowlist.json` (`logo-…`, empty = first letter; a missing logo is added there, then `npm run build:icons`). Also how to apply (*Web form*, *E-mail*, *ICPSR portal*, unknown), whether an account is needed, the application link (a URL, or the address for e-mail) and the platform information link. In idat one form is one platform; the services of a form (Google Maps, Facebook …) can each have their own type and logo in the *Provider and platforms* table, exported in `providers.json`, for when idat lists services. Validation rejects unknown types, logos and modalities. `python3 mappings/tools/platform_meta.py` drafted them on 2026-12-04 (operators from the DSA designations, from memory; empty links, modality and account from idat's seed) and marked them as suggestions: **Mark as checked** once verified. Backup: `.backups/ground_truth.before-platform-meta.json`.
  - **New MAIN question from this** creates a MAIN question from the platform question and maps it.
  - **Corrected questions from a CSV**: edit the export's `forms/<form>-questions.csv` (e.g. against the live form), keep it outside `export/` (it is rewritten), and run `python3 mappings/tools/update_platform_csv.py <file.csv> --platform <slug> --source "live form <date>"`. The CSV then decides text, type, required, options, details, *Asked for*, the form's condition, resolution, MAIN questions, operation and note; everything else on a question (limits, consents, per-item attributes, overrides, review) stays. Keys are taken as they are (suffixes like G24a are fine); questions missing from the CSV are removed, except those asked for none of the form's platforms (kept at the end under free keys). The platform is marked **updated from …**: `import_workbook.py --merge` leaves its questions alone from then on, and **+ question below** gives a suffix key (G35a) instead of renumbering. Google was updated this way from `sources/google-questions-updated-2026-12-02.csv` (live form, 2026-12-02).
  - **+ question below** (on each question) and **+ question at the top** add a platform question the workbook doesn't have yet, e.g. after a form change. Keys are the platform's prefix and the position, so the questions below are renumbered (AE26 → AE27 …), and their references follow: conditions on that platform's questions, and the limit cards drafted from them. An added question (`origin: "editor"`, badge "added") has an editable text, type, required, details and options, and can be deleted (the keys below move back).
  - A renumbered workbook question keeps its key in the workbook as `workbook_key` (shown next to it), so `import_workbook.py --merge` still matches it. The merge keeps added questions after the question they followed. Once the workbook has the question too, it is matched by its text (your decisions stay) and becomes a workbook question. The export uses the new keys: idat's platform fixtures change accordingly.
  - **Agrees to** (legal questions): one item for each thing the question asks people to declare, accept, acknowledge, commit to, certify or consent to, with the documents it refers to and whether it's optional.
- **MAIN questions**: edit text, category, type, *Answers per platform* (one answer for all platforms, or platform-specific answers, one per selected platform as in Figma 03.6; independent of the hierarchy, which is the broader question, `parent`), options, help and status.
  - **Options taken from each platform** (`"options_from": "platform"`, needs platform-specific answers): for a choice whose options differ per form, e.g. `accmod` (Meta M24: the MCL tools; AliExpress AE38: DataWorks, API, Both). idat asks it once per selected platform with that platform question's type and options. The MAIN page shows them per platform instead of its own type and options (edit them on the platform question, which gets an *options from this form* badge); a `show_when` on it picks from all platforms' options. Art. 40(12) forms only. Issues lists choice questions without options and such questions without platform-specific answers. The export writes `options_from` and `options_by_platform` to `granularity.json` and `input_type`/`options` on the platform's mapping in `vlopses/<slug>.json` (idat's `PlatformMappingComplex`); not to the seed, whose keys become `DSAQuestion` fields. Here you can also rename a key, which updates every reference, or delete an unused question.
  - Set the **ORDA alignment** here: an ORDA term, the match type, or a proposed new term.
  - The view lists every platform question that uses the MAIN question.
- **Wizard flow**: where idat asks each MAIN question. The wizard's steps are Choose platforms → Enter details → Review → Generate → Submit; the flow is the **sections** of *Enter details*, in order (the sidebar entries under "Enter your details", Figma 03.1). Independent of the groups: a section can take questions from any group. For each section you set:
  - its label (sidebar and heading), icon (a name in `idat/assets/icons/allowlist.json`; add one there and run `npm run build:icons`) and the description under its heading,
  - help for the whole section (tips and cards, see *Help* below),
  - its **pages**: with several, the sidebar lists them under the section by title, and the title is also the breadcrumb and the Back button, so each needs one (Issues lists sections with untitled pages). A page can have a description under its heading.
  - its **questions in order, page by page**:
    - **+ add MAIN question** moves a question to the end of the section's last page.
    - Drag a question by its ⠿ handle before or after another one, or onto a page (also in another section, and from the "Not in the wizard" list). ↑ ↓ do the same from the keyboard; at the edge of a page they move the question to the neighbouring page.
    - **×** takes a question out of the wizard (idat no longer asks it; it stays in its group).
    - **New page from here** starts a page with that question; **Join with page n** undoes it.
    - **Width** (full width, ½, ⅓) places questions next to each other: each page is a 6-column grid filled row by row in this order, so two ½ questions in a row share a line (e.g. first and last name). A preview under the page shows the layout. On small screens every question is full width.
    - The select on each row moves the question to another section or takes it out of the wizard. The MAIN question page has the same select (**Wizard section**).

  A MAIN question is on at most one page; one on none is not asked (listed at the top of the view and under Issues). A new MAIN question starts outside the flow. idat skips pages and sections without questions for the selected platforms.
- **Groups**: sort the questions in the editor (lists, sidebars, the platform view) and become the question's category in idat (`DSAQuestion.category`). Every MAIN question and platform question belongs to one; pick it on the question. A group has a label and a description (a hint in the editor) and lists its MAIN questions with their place in the wizard. Drag a question by ⠿ to reorder it within its group (the order of `main_questions`) or onto another group to move it there; drag a group by ⠿ in its heading to reorder the groups. You can add groups, reorder them, rename a key (every question follows), merge one group into another and delete an empty one. A group's **old keys** (`legacy`) are the category values it replaces: a workbook re-import and idat's data migration map them to the group. Merging keeps them.

  Until 2026-12-02 groups were also the wizard sections (with icon, help and pages); `python3 mappings/tools/split_flow.py` turned them into the first flow (one section per group, same order, labels, icons, help and pages).
- **Profile**: the fields a researcher keeps in their account, in three parts: the **researcher profile** (one per account), **affiliation** fields (user × organisation: position, unit, verified e-mail; one set per affiliation, and an application uses the selected one, the primary by default) and **organisation** fields (name, type, website, ROR id, address: one record per institution, shared by every account affiliated with it). Add, rename (MAIN questions follow) and delete fields here; **In idat** marks fields idat's models already have. The defaults come from the Figma profile screens 09.1/09.2; the personal e-mail is left out because the profile promises it is never sent to platforms. The `org-*` questions prefill from `organisation.*` (since `tools/lists_v2.py`; type, website, ROR id, street and postcode, and `org-role` ← `affiliation.position`, are suggestions to accept or reject).
  - On a MAIN question, **Prefill from** points it to a field (`prefill: "<scope>.<key>"`): idat fills the answer from the profile and the researcher can skip the question or change the answer. **+ new profile field from this** creates a field from the question.
  - **Same as institution**: a researcher profile field can fall back to a field of the researcher's *primary* affiliation (`same_as: "organisation.<key>"` or `"affiliation.<key>"`) unless the researcher specifies otherwise. Fields with the same `same_as_toggle` share one "Same as my primary affiliation" switch in the profile, on by default (Figma 09.1, and 09.1b with the switch off). The researcher's location uses it: `profile.country`/`state`/`city` fall back to `organisation.country`/`state`/`city` (toggle `location`), and prefill `researcher-addr-country`/`-state`/`-city`; the organisation fields prefill `org-addr-country`/`-state`/`-city`. Set it in the **Same as institution** column; the input types must match. `profile.json` carries `same_as` and `same_as_toggle`, and `report.md` names the boolean the profile model needs.
  - `python3 mappings/tools/suggest_prefill.py` suggested the first links (2026-12-01): first and last name and ORCID from the profile; institutional e-mail, organisation and department from the affiliation. Accept or reject them on the MAIN question; a rejected one is not suggested again.
- **Help** (on each MAIN question and each wizard section). idat shows it in the wizard's help panel as `WizardInfo` records (`idat/dsa40_wizard/models.py`, edited in the admin): cards with `<c-help.insight-card>`, tips with `<c-help.accordion>`. The mapper keeps richer help and the export flattens it to that (`seed/wizard_infos.json`, below):
  - the **helper line** under the field (`help`; it goes into the DSAQuestion seed, not into a WizardInfo),
  - **tips**: questions with answers, shown as accordions in the help panel → WizardInfo presentation `accordion`,
  - **cards**: kind *Requirement*, *Common pitfall*, *Tip* or *Community insight* → WizardInfo presentation `card` with the idat tone closest to the kind's look: requirement → `neutral` (grey), pitfall → `insight` (yellow), tip and community → `info` (blue). A card without an eyebrow is titled with its kind ("Common pitfall"). A card can be for one platform: WizardInfo can't be limited to a platform, so the title names it ("LinkedIn · Common pitfall") and the record keeps `platform`. The footer (source) and URL become the last lines of the body. A community card's sample size `n` is not exported (idat has no rule for it yet).
  - The editor's preview uses idat's card colours and default icons.
  - **Formatting** of tip and card texts: `**bold**`, `*italic*`, `[link text](https://…)`, lines starting with `- ` for a bullet list, and a blank line between paragraphs. The **B**, *I*, link and list buttons above each text (and Ctrl+B / Ctrl+I) insert it. HTML is not allowed: it shows as plain text. idat's help panel shows WizardInfo bodies as plain text (`|linebreaksbr`), so `wizard_infos.json` drops the stars and writes links as "text (url)"; `help.json` keeps the markup.
  - **`seed/wizard_infos.json`**: one record per text, with WizardInfo's fields (`presentation`, `tone`, `order`, `title`, `body`) and its targets by key instead of pk: `sections` (QuestionCategory values), `dsa_questions` (DSAQuestion keys); `steps` and `vlopse_questions` stay empty. The same text on several targets is one record. Also `suggested` (still to review) and `platform`. Help on legal documents has no WizardInfo target yet and is left out. Loading it into idat needs a data migration or command that looks the questions up by key (not written yet).
  - **Cards from form limits** (e.g. "TikTok asks for this together with Last name in one field: at most 50 characters") are stored on the MAIN question as suggestions with `from_limits: "<slug>:<question key>"`. Accept, edit or **Reject** them like any suggestion; a rejected one is remembered in `limit_cards_rejected` and not offered again. Above the help, the MAIN question page offers cards for new limits, flags cards whose limits changed ("Update as suggestion") and can offer rejected ones again. `python3 mappings/tools/suggest_limit_cards.py` adds the missing ones for all MAIN questions (first run 2026-12-01: 58 cards).
- **Show only when** (follow-up questions): a MAIN question can be asked only while another one has given values, e.g. `collab-list` and `collab-lead` while `collab-binary` is Yes, or the free text `org-role-other` while `org-role` is "Other". The rule sits on the dependent question: `"show_when": {"question": "collab-binary", "values": ["Yes"]}`, or several conditions combined with AND or OR: `{"all": [condition, …]}` / `{"any": [condition, …]}`. Set it under **Show only when** on the MAIN question page (**+ condition on…**, and "all conditions hold (AND)" / "any condition holds (OR)" once there are two); a choice question that offers "Other" has a shortcut, **"Other" opens a text field**, which links `<key>-other` (or creates it).
  - idat keeps the dependent question where it is defined (its section, page and order) and asks it only while the conditions hold, also when they are on questions in another group; requires it then (if it is required) and clears it otherwise; a hidden question hides its own dependents. It is listed in the review only while it is asked. When no selected platform asks a condition's question, idat adds it to the form (required if a required question depends on it). The sidebar lists them under the question of their first condition when both are in the same group, otherwise in place with "when …"; the group page marks them "when …".
  - **When not asked, send …** (`when_hidden` on the MAIN question): what platforms receive while the rule hides the question, e.g. "No collaborations are planned" for `collab-list`. It applies only when the rule hid the question, not when the researcher left a shown question empty. A platform question can override it per MAIN source (**If not asked** on its row; `"when_hidden": {"collab-list": "None"}`), e.g. for other wording or one of the platform's own options. Operations receive the text like an answer. The review shows such questions greyed out: "Not asked. Sent as: …".
  - **Platforms that would get nothing**: Issues and the MAIN question page list platform questions mapped to a dependent question whose platform does not ask every question of its rule (e.g. Meta M27 asks for collaborators but not whether there are any), as long as neither the MAIN question nor the platform question sets a value for "not asked".
  - "Other" free text, by platform: a platform with its own choice and "Other" text (Meta M16/M17, TikTok T8/T10) maps choice to choice and text to text; a platform with a text field only ("Job title": Google G11, Booking B9, AliExpress AE28) maps both with operation **`or-other`** (the text when "Other" was chosen, else the chosen option(s)); a platform with a choice and no text (DSA Access Portal AP7) maps the choice only and receives "Other" without the text.
  - The export writes accepted rules into the seed (`show_when`, `when_hidden`) and platform overrides into `vlopses/<slug>.json` (`"when_hidden"` on the mapping); idat's migration 0004 loads the seed values into `DSAQuestion.show_when` / `when_hidden`, also in existing databases. `python3 mappings/tools/show_when.py` converted the earlier "other" links (2026-12-02) and suggested seven follow-ups taken from the platforms' conditions (collab-list, collab-lead, collab-share, funding-sources, commercial-interests-text, prev-application-text, tech-client-project-ids): accept or reject them in the editor. Issues also lists choice questions that offer "Other" without a text question; the shortcut puts a new text question right after its choice.
- **Validation**:
  - each platform question has **Limits**: what its form enforces (characters, words, format, file types and size, number of files or items, months),
  - each MAIN question has **IDAT's rule** for the answer, and a table of the limits of every platform question mapped to it, with the strictest values. Limits that no single answer can meet (e.g. Meta asks at least 2,000 characters where YouTube allows 1,500 for two answers together) show as a conflict: the MAIN question is too coarse for those platforms.
- **Legal**: the legal documents (terms, policies, agreements) that legal questions refer to, with kind, status (found, unconfirmed, not found), URL, a note and the saved copy. It also lists, per question, what it asks people to agree to.
- **Operations**: the catalogue. *implemented* is read live from `hydrate_operator()` in `validation/operator.py`.
- **Issues**:
  - errors, which block saving,
  - consistency checks: a question mapped to a MAIN question and one of its narrower questions, composed questions marked "same level", input types or options that don't fit the MAIN question, limits that conflict, a platform question in another group than its MAIN question,
  - suggested limits and help texts to review,
  - open questions,
  - questions with several sources but no operation,
  - operations idat doesn't implement,
  - conditions that are free text only,
  - invalid keys,
  - unused MAIN questions,
  - MAIN questions without an ORDA term.

Save with **Save** or Ctrl+S.

- The server validates the file and refuses to save it if it changed on disk since you loaded it.
- The previous version goes to `mappings/.backups/` (gitignored, last 100 kept).
- Commit `ground_truth.json` so that decisions are reviewed in diffs.

## Legal documents

`legal_documents` in `ground_truth.json` lists the documents that legal questions refer to. Each legal platform question records its `consents`. The list was compiled on 2026-11-26 from the form texts, the platforms' researcher pages and a web search:

- **Not found or not confirmed** (as of 2026-12-03):
  - Percent's terms and privacy policy aren't public.
  - X's commercial-use terms, which AWO cites, return 404.
  - TikTok's security measures are probably Schedule C of the Research Tools Terms (unconfirmed).
  - Meta's DPA is its general Global Data Protection Addendum.
  - Issues lists them all.
- **Documents AWO analysed** were added on 2026-12-03: TikTok's Compliance Certification, its Global Data Sharing Research Appendix and Developer terms, and LinkedIn's Research Tools terms. The current TikTok Research Terms no longer reference the appendix or the Developer terms; they are kept for comparison.
- **Text copies:** `python3 mappings/tools/fetch_legal.py` saves a copy of each document to `mappings/legal/<id>.txt`, with date and SHA-256. It records them in the document's `snapshot`, and a later run reports which documents changed. Pages that refuse automated requests (Meta) or are rendered by JavaScript (Google's Acceptable Use Policy, AliExpress's researcher terms, SHEIN) need saving from a browser under the same name. Browser copies are saved as `mappings/legal/<id>.pdf` with a `.txt` extract beside it; the `snapshot` records both. Ten were saved this way on 2026-12-03, including the Google APIs Terms of Service, which the Search terms bring in.
- **From formwatch:** formwatch archives every document the forms link to, in its signed-in browser (see its README). `python3 mappings/tools/fetch_legal.py --formwatch [DIR]` (default `../formwatch/data/documents`) copies those captures to `legal/<id>.txt` and `.pdf` (a PDF saved by hand is kept). The snapshot records `source: "formwatch"`, and a change is reported only between two formwatch copies, because the extracted text differs from a urllib copy. A capture belongs to a document when its URL, the URL it redirected to, or one of the document's `urls` aliases is the same, apart from the fragment, tracking and language parameters and a trailing slash. Two lists go to `mappings/live/legal.md` and to `live.json`, which the editor shows under Issues: links that match no document, and documents a form linked to before but no longer does.
- **Versions:** every copy whose text is new (SHA-256) is also kept in `mappings/legal/history/<id>/<date>-<sha8>.txt`, with the page it came from (`.html.gz` from urllib, `.mhtml.gz` from formwatch's browser, `.pdf`), listed in `legal/history/index.json`. `fetch_legal.py --seed-history` once kept the copies of 2026-12-03 as version 1. A URL that serves a PDF is refused by the urllib fetch (no PDF parser in the standard library): save its text by hand. `fetch_url` fetches from a machine-readable address instead of `url` (EUR-Lex refuses automated requests, so the laws come from the Publications Office's Cellar).
- **In the editor (Legal):** **Fetch copies…** starts `fetch_legal.py` (urllib, or formwatch's captures) and shows its progress. A document's page has its **Text** in any version, the archived **Page** (shown offline in a sandbox; its scripts are removed), **Changes** between two versions (by paragraph, then by word), and **Help**. **Mark newest version as reviewed** stores `reviewed: {sha256, date}`; Issues lists documents changed since.
- **Passages:** select a clause in the Text view and **Highlight selection**: it becomes a passage (`legal_documents[].passages`) with a label, an issue and a rating from `legal-analysis.md` (§4 issues; within / beyond / unclear), the MAIN questions it bears on (`relevant_to`) and a note. A passage stores its quote and 40 characters on each side (`tools/passages.py`), so it is found again in a newer version: **found** (verbatim), **wording changed** (the closest wording, ≥ 0.8 similar) or **missing**; the last two go to Issues. It is highlighted in the archived page too.
- **Citing:** a help tip or card anywhere (MAIN question, wizard section, legal document) cites a passage with its **passage** field (`<document id>#<passage id>`). The export adds `citation` to it in `help.json`: the quote, the document and a link to the live page that scrolls to the clause (a text fragment, `#:~:text=`, in browsers that support it). The DSA's Art. 40(12) (`dsa#art-40-12`) is cited this way by two cards.
- **Help on documents:** a document's tips and cards (Help view) are exported to `help.json` → `documents`. `python3 mappings/tools/suggest_legal_help.py` drafts them from `legal-analysis.md`, marked as suggestions: a passage wherever a phrase the analysis quotes is in the document verbatim, a pitfall card for every clause rated *beyond* (citing its passage when there is one), and cards from each platform's box (§1). A second run adds nothing (`origin`); the cards whose clause wasn't found are listed, to highlight by hand.
- **Laws and reference texts** (kinds `law`, `reference`): the DSA, the Delegated Regulation (EU) 2025/2050 on data access and the GDPR, fetched from EUR-Lex's Cellar, and AWO's report and model agreement. They're not linked from platform questions; cite their passages like any other.
- **Analysis:** `mappings/legal-analysis.md` is written for researchers, in the style of AWO's report for Mozilla (*Towards Fairer Terms for Data Access under Art. 40(12) DSA*). It has a box per platform on what to check before applying. It goes through AWO's issues, plus changes to the terms, governing law, costs and the opt-ins on the form. Each issue has a benchmark (Art. 40(12), the GDPR, AWO's model agreement), each platform's clause and a rating: within, beyond or unclear. The AWO report and model agreement are in `legal/` as reference copies (`awo-*`).

## Consent stays on the platform

A tick in idat is not consent: the platform needs it from the researcher, on its own form, when they apply (`legal-analysis.md` §7). The resolution **On the platform** (`on-platform`) says so: the researcher answers the question on the platform's form, and idat explains it instead of collecting it.

- `python3 mappings/tools/consent_on_platform.py` (2026-12-03) suggested it for the 22 questions mapped only to `legal-consent` or `legal-agreement` (`decided_by: "suggestion"`, under Issues). Choosing **Mapped** again restores the mapping (the MAIN source is kept), and a later run leaves it. Those two MAIN questions left the wizard flow; they're kept, so answers already given aren't lost. The confirmation questions mapped to `confirmation-4012` (Booking.com, Bing, LinkedIn) and YouTube's demo-account question were left for a decision.
- A consent item records the clauses it agrees to (`passages`, picked from its documents' passages on the question). Issues lists consent questions still answered from MAIN, and on-platform items without clauses.
- The export writes no mapping for them. `legal.json` → `handover` lists, per platform, what each asks the researcher to agree to, with documents and clauses; `help.json` gives each MAIN question the passages whose `relevant_to` names it, with their platforms (none for laws: they apply everywhere). The **Handover preview** on the Legal page shows what a Terms step would present for one platform.
- **idat follow-up (not done):** stop asking `legal-consent` / `legal-agreement`, migrate or drop the answers already given, and build the Terms step, the help-panel passages and the handover checklist (templates via figma-sync). The export report says so.

## European Commission documents

`ec_documents` in `ground_truth.json` indexes the Commission's DSA enforcement documents, as listed on its page of designated VLOPs and VLOSEs. Each item there (designation, request for information, proceedings, preliminary findings, commitments, fine, action plan …) links to a decision PDF and/or a press release. On 3 December 2026 the page had 190 links to 111 documents.

- **Update:** `python3 mappings/tools/ec_documents.py --fetch` reads the page, adds new documents and reports them, then saves a copy of each new one to `legal/ec/<id>.txt` (and the PDF for decisions). The press corner's JavaScript pages are read through its JSON API. Published documents don't change, so only new ones are fetched (`--refetch` for all).
- **Each entry:** id (`ec-<date>-<service>-<action>-<kind>`), date, action, action type, kind (decision, press-release, summary, annex, commitments, statement), the services and the mapper's platform slugs. Status is `listed` or `no-longer-listed`. `ec_source` records the page's own update date.
- **Watching:** formwatch's info page `ec_vlops` watches the page every day. A new enforcement line shows up in its report as text added; then run the script.
- **Citing:** a help tip or card can cite any legal or Commission document with `"doc": "<id>"`. The editor offers the ids; validation rejects unknown ones; the export fills an empty URL and source from the document. The Legal page lists the Commission documents, filterable by platform.

## Re-import a newer workbook

```sh
python3 mappings/tools/import_workbook.py mappings/Forms_combined_<date>.xlsx --merge
```

The merge adds new questions, MAIN questions and platforms, and refreshes question texts and platform metadata. Every platform question records who decided its mapping (`decided_by`):

- **`workbook`:** untouched; the new workbook's mapping replaces it.
- **`editor`:** changed in the editor. Kept, and the workbook's differing mapping is reported.
- **`suggestion`:** proposed by a script and awaiting review. Kept as well.

MAIN questions edited in the editor (`edited`) or marked final also keep their fields, and so do ORDA alignments. Re-importing the same workbook changes nothing.

It prints what changed. That includes questions where the workbook's mapping now differs from the decision in the editor. Rows that disappeared from the workbook are kept and get a note.

Notes on the importer:

- Sheets without questions are skipped: Amazon Store, ChatGPT, Pornhub, Reddit, Roblox, Wikipedia, XNXX and Zalando.
- DSA_Access Portal rows have no ids, so they get `AP1…` in sheet order.
- Workbook conditions are structured only when that is unambiguous (`if T2 == X AND T3 != Y`).
- Google's nicknames in conditions (`service`, `partners`, `dataSec`) are resolved to G1, G16 and G29.
- Conditions with `OR` or free text (`logged-out`) keep only their raw text, because idat's conditions only support AND. Resolve those in the editor. (`import_workbook.py` also leaves value lists and `includes` unstructured; `update_platform_csv.py` and the editor's **+ condition** read them.)
- Options are split on `;` or new lines. A single comma-separated line is split on commas only when all parts are short and plain, because some options contain commas themselves.

## Check against the live forms (formwatch)

[formwatch](https://github.com/data-access-collab/formwatch) is a separate tool: it opens every platform form once a day and records its fields (question, type, required, options, character limit, which answers show it). Clone it next to idat (`dsa40/formwatch` beside `dsa40/idat`); its README covers setup. Its platform ids are the slugs here.

```bash
python3 mappings/tools/formwatch_sync.py                  # report only: mappings/live/<slug>.md + live.json
python3 mappings/tools/formwatch_sync.py -p x --link      # store the matches as suggested links
python3 mappings/tools/formwatch_sync.py --apply-limits   # live maxlength → suggested max_chars
python3 mappings/tools/formwatch_sync.py -p temu --write-csv /tmp/fw   # a CSV to review, then:
python3 mappings/tools/update_platform_csv.py /tmp/fw/temu-questions.csv --platform temu --source "formwatch <date>"
```

(`just mapping-formwatch …` runs the first line.) It reads `../formwatch/data/snapshots/` (`--snapshots` for another place) and skips platforms whose last capture wasn't `ok` (`login_required`, `blocked` …).

**In the editor:** the **Live forms** page starts a formwatch run (**Run…**: platforms, or only a sign-in check, with an estimate from the last durations), shows its progress while it runs (per platform: state, branches of the budget, the answer being tried and a strip of the branches, `+` new fields, `=` nothing, `!` failed; the log), stops it, and runs the sync. Its table has, per platform, the last capture, the differences, formwatch's versions (pick two to compare them) and **Mark newest version as reviewed** (`live_reviewed`). `serve.py --formwatch DIR` points it at another formwatch checkout (default `../formwatch`, with its `.venv`). A run started elsewhere shows too (formwatch's `data/progress.json`).

- **Matching:** each live field is matched to one platform question: by its stored link (`live_key`) first, then by similar text, a compatible type and shared options. A reworded question still matches; an unrelated one doesn't (below 0.6).
- **Report:** live fields with no question, questions not seen on the live form (conditional ones may sit in a branch formwatch didn't open), and for matched pairs differences in wording, required, type, options and character limit; the live form's conditions are listed next to the question's for information. The editor shows them under Issues (**Live form differs**), read from `mappings/live/live.json` (generated, not committed).
- **Nothing is decided for you.** `--link` stores `live_key` with `live_key_suggested: true`: accept or unlink it on the question (**Live form** row). `--apply-limits` writes suggested limits and never touches limits decided in the editor. `--write-csv` writes the review CSV in the format of `export/forms/`: keys and decisions stay; only what the report flags changes; new live fields get suffix keys (G24a) and resolution `unmapped`; questions not seen get a note starting with CHECK (delete the row if the question is really gone). `update_platform_csv.py` applies it as before.
- **Matching** also uses a live field's hint (placeholder or description) and section heading, so Pinterest's short "Data request" matches the workbook's long question and its two "City" fields go to the right questions. Wording counts as different only when the question is none of label, hint, label + hint or label + (part of) section. Options written as a placeholder ("[Global Countries]", "all countries") aren't compared. One file upload left on each side is paired.
- **State on 2026-12-03** (public forms; the login platforms need `setup`): X 11/11 fields matched, Shein 14/14, Pinterest 20/20, LinkedIn 29/30, Booking.com 24/25, Temu 28/30, XVideos 7/8. What's left is real: e.g. LinkedIn labels the storage-country question "Organization Country", Booking.com asks a "Research Title", XVideos takes an attachment, Temu's date range is two inputs. Bing's form, also behind Microsoft's own link (aka.ms/bing-researcher-form), answers "This form doesn't exist".

## Export to idat

```sh
just mapping-export              # writes mappings/export/ (gitignored) and prints report.md
just mapping-export --install    # also overwrites fixtures/vlopses/<slug>.json for platforms idat knows
```

- Only Art. 40(12) platforms get `vlopses/<slug>.json`. The Portal only gets its seed file.
- `seed/vlopses.json` is idat's platform seed (one `Vlopse` per Art. 40(12) form, the format of `idat/vlopse/migrations/data/0002_initial_data.json` plus operator, platform_type and logo). A form idat already has keeps idat's name (X.com → X). `report.md` lists what would change in idat, the platforms only idat has, unchecked suggestions and links that contradict the modality. `--install` doesn't touch it: idat needs a data migration after vlopse 0003 to load it.
- `seed/wizard_infos.json` is the help as `WizardInfo` records (see *Help* above); `--install` doesn't touch it either.
- `profile.json` holds the profile and affiliation fields with the MAIN questions each prefills; `report.md` lists the fields idat's models still need.
- `categories.json` holds each group's key, label, description and old keys; `flow.json` the wizard sections in order with their pages (title, description) and questions (`{key, width}`); `help.json` the help per section and per MAIN question. idat still builds its sections from the groups and has no pages; the seed lists the questions in flow order, and `report.md` sums up the flow and the questions outside it. `legal.json` holds the legal documents (with the questions that use them) and each legal question's consent items. Labels changed in the editor are listed in `report.md`, and the seed files carry them.
- `granularity.json` holds the MAIN hierarchy, the checklist links, and which platform question asks each MAIN question at which relation.
- Only *mapped* questions become mappings. A single source without an operation becomes a string; anything else becomes `{src, operation}`.
- A mapped question with an operation needs no MAIN source: it is exported as `{src: [], operation}`. Without an operation, a mapped question needs a source (optional ones are skipped with a warning).
- Conditions are keyed by MAIN key, as in the existing `tiktok.json`.
- Questions with several sources but no operation are skipped and reported. idat's `NoopOperator` cannot handle a list.
- `seed/` holds the MAIN questions and platform questions in the format of data migrations 0002/0003, with `granularity` and `Resolution` kept.

Check `report.md` before you use `--install`:

- **Meta's idat question keys follow an older numbering** than the workbook (in idat M3 is the first name, in the workbook M1 is). 29 keys have a different text.
- The same applies to 3 Google keys and 1 YouTube key.
- Installing their fixtures therefore needs a new data migration that reseeds these platforms' `VLOPSEQuestion`s from `export/seed/0003_initial_data_vlopse_questions/`. Otherwise the mappings point at the wrong questions.
- AliExpress, Booking.com, Shein, Temu, XVideos and the DSA Access Portal are not in idat yet. They need a `Vlopse` row and questions first.
- `make-report`, `make-duration`, `make-data-summary` and `make-address` are used but not implemented in `operator.py`.

## ORDA (https://w3id.org/orda)

MAIN questions are aligned to **ORDA 1.1.0 (draft)**. The draft is in `ORDA.merged.ttl` and is generated by `tools/merge_orda.py`, which needs `pip install rdflib`. It merges two versions:

- **0.8.0 (`ORDA.ttl`)** is the base. It contributes:
  - CERIF 2 for people, organisations, projects, funding and publications,
  - the OWL Time/PROV process model,
  - the Art. 34/35 vocabularies, which `ORDA.shacl.ttl` checks.
- **1.0.0 (published)** contributes:
  - DPV safeguards and data-management-plan axioms,
  - the access period,
  - the Art. 40(8)(e) justification,
  - platform accounts and platform individuals,
  - the request status scheme.

1.0.0 terms that the merge replaces stay in the file as `owl:deprecated`, with `dcterms:isReplacedBy`.

**Proposed new terms** live in `ORDA.proposed.ttl`, each marked `vs:term_status "proposed"` until agreed:

- `orda:AccessCase`: the record of everything about one request. It is reached with `orda:belongsToCase` and has `concernsRequest`, `concernsProject`, `concernsService` and `openedBy` (the applicant, as opposed to `orda:madeBy` for the principal researcher).
- `orda:AccessIssue`, with `IssueRaised` and `raisesIssue`.
- `orda:resultingStatus`: the explicit status after a process activity.
- The Art. 40(12) steps `ApplicationWithdrawn`, `InformationRequested` and `InformationProvided`, with the Draft, Information requested and Withdrawn statuses.
- `orda:providedBy`, from a designated service to its provider.

`ORDA-merge-notes.md` lists every added, deprecated, extended and proposed term. To rebuild the draft:

```sh
python3 mappings/tools/merge_orda.py --base mappings/ORDA.ttl --other <ORDA 1.0.0 .ttl> \
    --proposed mappings/ORDA.proposed.ttl --out mappings/ORDA.merged.ttl --notes mappings/ORDA-merge-notes.md
```

Notes on the snapshot and the editor:

- `orda_terms.json` is the editor's snapshot of the merged file. Regenerate it with `python3 mappings/tools/fetch_orda.py --file mappings/ORDA.merged.ttl`.
- Each MAIN question gets an **ORDA path**: a SPARQL-style property path that starts at the submitted application (`orda:DataAccessApplication`) and ends at the answer.
  - Steps are joined by `/`, and `^` marks an inverse step. For example, `orda:madeBy/orda:hasPersonName/cerif-person-name:firstNames`.
  - Everything else about the request is reached through its case: the applicant is `orda:belongsToCase/orda:openedBy`, the project is `orda:belongsToCase/orda:concernsProject`, and the access period is `orda:belongsToCase/orda:concernsRequest/…`.
  - The principal researcher stays `orda:madeBy`.
  - Steps that use proposed terms show a "proposed" badge in the editor.
  - The editor checks every step against the snapshot and flags unknown or deprecated steps.
- 52 paths were pre-filled as **suggestions**. They appear under Issues until you accept or change them.

The export writes two files to `orda/`:

- **`main_orda_alignment.ttl`** turns every MAIN question with a path into a SHACL property shape (`sh:path`, `sh:name`, `sh:in`, a SKOS match) on a node shape for `orda:DataAccessApplication`. It is a machine-readable form definition that SHACL tooling can validate application data against.
- **`orda_gaps.md`** lists MAIN questions that ORDA can't express yet, such as preferred name, phone, street/postcode/region, organisation type and role, the CV and the technical setup.

The IRI namespace for MAIN questions (`https://w3id.org/orda/idat/question/`) is a placeholder; pass another with `--question-base`.

## Limits, help drafts and the consistency review

- `python3 mappings/tools/parse_constraints.py` reads the free-text limits in a platform question's details and comments ("max 200 chars", "Accepted formats: pdf, Maximum 5 files, up to 5MB each") and writes them as **suggested** `constraints`. Limits decided in the editor are never touched.
- `python3 mappings/tools/draft_help.py` adds the first help drafts (2026-12-01), marked as suggestions. They're drafted for Art. 40(12) applications from the DSA, the Delegated Act on data access, Weizenbaum Policy Paper 14, the Tech Policy Press article on the X decision and the DSA 40 Collaboratory FAQ (`design/background/`). They're paraphrased, and each names its source.
- The consistency review of 2026-12-01 left `CHECK:` notes and suggested remaps (`decided_by: "suggestion"`, the note records the previous mapping) under Issues. It also added the suggested MAIN question `research-abstract` for LinkedIn L19's 250 characters.
- `python3 mappings/tools/upgrade_ground_truth.py` upgraded the file to version 2 (editable groups). Running it again changes nothing.

## Format of `ground_truth.json`

```jsonc
{
  "version": 1, "source": "Forms_combined_261112.xlsx",
  "operations": [{"key", "description", "comments", "implemented"}],
  "profile_fields": [{"scope": "profile|affiliation|organisation", "key", "label", "input_type", "in_idat", "note",
    "same_as": "affiliation.<key>", "same_as_toggle"}],
  "categories": [{"key", "label", "description", "legacy": ["<old category key>"]}],
  "flow": [{"key", "label", "icon", "description",
    "pages": [{"title", "description", "questions": [{"key": "<MAIN key>", "width": "half|third"}]}],
    "tips": [{"id", "title", "body", "source", "url", "doc", "passage", "suggested"}],
    "cards": [{"tone", "platform", "eyebrow", "body", "footer", "url", "sample", "doc", "passage", "suggested", "origin"}]}],
  "legal_documents": [{"id", "publisher", "title", "kind" (… law, reference), "url", "fetch_url", "status", "checked", "note",
    "urls": ["<other URL of the same document>"],
    "snapshot": {"file", "retrieved", "sha256", "chars", "pdf", "source", "formwatch_id", "linked_from"},
    "reviewed": {"sha256", "date"} (the version last read),
    "passages": [{"id", "quote", "prefix", "suffix", "label", "note", "issue", "rating", "relevant_to": ["<MAIN key>"],
                  "sha256" (the version it was made on), "created", "suggested", "origin"}],
    "tips": [], "cards": []}],
  "main_questions": [{"key", "text", "category", "prefill", "input_type", "options": [], "granularity",
    "help", "comments", "orda": {"term", "match", "path", "workbook", "proposed", "suggested"},
    "origin", "status", "card": {"name_from", "noun", "add_label", "description", "min", "max", "questions": [{"key", "width"}]} (on input_type "list": the Item Block; its questions are the entry questions, asked once per entry), "link_people": true|false, "link_by": "<entry question key>" (with link_people: its answer finds a registered user), "like": "<MAIN key>",
    "show_when": {"question", "values": []} | {"all" | "any": [{"question", "values": []}]},
    "show_when_suggested", "show_when_rejected", "when_hidden": "text",
    "tips": [], "cards": [], "validation": {<rules>}}],
  "platforms": [{"slug", "name", "idat_fixture", "info_url", "form_url", "account_required",
    "modality", "comments", "provider", "services": [{"key", "name", "option"}], "service_question",
    "questions": [{"key", "section", "text", "input_type", "type_raw",
      "category", "required", "options", "details", "comments", "linked_docs",
      "condition_raw", "conditions": [{"question_id", "operator", "value"}] (operator eq, neq, in, not_in, contains, not_contains, answered, empty; value a list for in/not_in, "" for answered/empty),
      "resolution", "decided_by", "consent_migration", "src": [], "operation", "when_hidden": {"<MAIN key>": "text"}, "review", "note",
      "origin": "editor" (added in the editor), "workbook_key" (its key in the workbook, if renumbered),
      "live_key": "<formwatch field key>", "live_key_suggested" (link to the live form field, tools/formwatch_sync.py),
      "services": ["<service key>"] (asked for these platforms only; absent = all),
      "list": {"key": "<list key>", "items": ["<item key>"] | null, "mode": "joined|per-item", "min", "max", "suggested"},
      "constraints": {<rules>, "note"}, "constraints_suggested",
      "consents": [{"kind", "text", "docs": ["<legal document id>"], "passages": ["<doc>#<passage>"], "optional"}]}],
    "live_reviewed": {"formwatch", "captured_at", "sha", "date"} (the formwatch version last checked)}]
}
```

`<rules>`: `min_chars`, `max_chars`, `min_words`, `max_words`, `format` (email, url, https, orcid, phone), `file_types`, `max_mb`, `max_files`, `max_months`, `min_items`, `max_items`.

`category` is a group key. `input_type` uses the values of `InputType` in `idat/dsa40_form_handler/models.py`. idat's `QuestionCategory` still lists the original keys: once groups differ from them, the export report names the model change and the data migration (old key → group) that installing them needs.

## Later integration into idat

The editor is plain HTML/JS against two JSON endpoints (`GET`/`PUT /api/data`), so a staff-only Django view can serve the same files later. Persisting `resolution` and `granularity` in the models would let the wizard compute the "+N platform-specific questions" shown in `platform_card.html`.
