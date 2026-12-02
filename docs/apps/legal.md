# Legal

`idat.legal` holds the terms of use, privacy policy and imprint, versioned and edited in
the admin, and records which terms version a user accepted.

## Routes

| URL                          | What                                                             |
|------------------------------|------------------------------------------------------------------|
| `/legal/<kind>/`             | The version in effect; 404 until one is published                |
| `/legal/<kind>/versions/`    | Version history: all published versions                          |
| `/legal/<kind>/v/<number>/`  | One version; old and upcoming ones say so, drafts are staff-only |

`<kind>` is `terms-of-use`, `privacy-policy` or `imprint` (`LegalDocument.Kind`; the
three documents are created by the first migration).

## Versions

- A version (`LegalDocumentVersion`) is numbered per document and starts as a **draft**.
- The **Publish** action in the admin publishes it.
- A published version stays editable for convenience (e.g., to fix typos - `updated_at` records
  the datetime of last edit).
- Publish substantial edits as a new version through **Duplicate as new draft** in the admin.
- A published version can be deleted for a day after publishing (to undo a mistake),
  as long as nobody has accepted it.
- The version **in effect** is the newest published version whose effective date has passed or is today.
  Publishing with a future date schedules it.

## Body

Paste the Markdown of the legal document to body. Automatically numbers `##` and
`###` headings. The HTML is sanitized with nh3: paragraphs, lists, links and emphasis only.
Details in `rendering.py`.

## Terms acceptance

Sign-up requires ticking "I accept the Terms of Use" (linked to the version in effect).
The page sends the version it showed (`terms_version`). `AccountAdapter.save_user` then records that
version as a `TermsAcceptance` (read-only in the admin), only when the box was ticked.
Sign-up is closed while no ToS are published.
