/* Legal documents: versions, the document page (text, archived page, changes between versions), review marks and
   fetching new copies. Loaded after app.js and live.js; the Legal table itself is renderLegal() in app.js.
   Versions come from mappings/legal/history/ (tools/fetch_legal.py). */
"use strict";

const LG = { timer: null, lastState: null };
const legalVersions = (id) => (S.legalHistory || {})[id] || [];
const lgShort = (sha) => (sha || "").slice(0, 12);

/* The "Copy" cell of the Legal table: the current copy, its versions and whether the newest was reviewed. */
function legalCopyCell(d) {
  const vs = legalVersions(d.id);
  const newest = vs[vs.length - 1];
  const rv = d.reviewed;
  const state = !newest ? "" : !rv ? (vs.length > 1 ? `<span class="badge warning">${vs.length} versions, not reviewed</span>` : `<span class="badge">not reviewed</span>`)
    : rv.sha256 === newest.sha256 ? `<span class="badge success">reviewed ${esc(rv.date)}</span>` : `<span class="badge warning">changed since review</span>`;
  const copy = d.snapshot ? `<code title="SHA-256 ${esc(d.snapshot.sha256)}">${esc(d.snapshot.file)}</code><br>${esc(d.snapshot.retrieved)} · ${d.snapshot.chars} chars${d.snapshot.source ? ` · ${esc(d.snapshot.source)}` : ""}` : `<span class="muted">none</span>`;
  return `${copy}<div>${vs.length ? `${vs.length} version${vs.length > 1 ? "s" : ""} ` : ""}${state}</div>
    ${vs.length ? `<a class="btn btn-small" href="#/legal/${encodeURIComponent(d.id)}">Open</a>` : ""}`;
}

/* ---------- document page ---------- */
function lgHash(id, params) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v));
  return `#/legal/${encodeURIComponent(id)}${q.toString() ? `?${q}` : ""}`;
}

async function renderLegalDoc(id, params) {
  const d = legalDocs().find((x) => x.id === id);
  if (!d) { app().innerHTML = `<p class="err-text pad">No legal document “${esc(id)}”. <a href="#/legal">Back to Legal</a></p>`; return; }
  const view = params.get("view") || "text";
  const vs = legalVersions(id);
  const cur = params.get("v") || lgShort(vs[vs.length - 1]?.sha256);
  const p = { view, v: params.get("v"), a: params.get("a"), b: params.get("b") };
  const verOpt = (sel) => vs.map((v, i) => `<option value="${esc(lgShort(v.sha256))}" ${lgShort(v.sha256) === sel ? "selected" : ""}>${esc(v.retrieved)} · ${esc(v.source)} · ${v.chars} chars${i === vs.length - 1 ? " (newest)" : ""}${d.reviewed?.sha256 === v.sha256 ? " ✓ reviewed" : ""}</option>`).join("");
  const newest = vs[vs.length - 1];
  const reviewedNewest = newest && d.reviewed?.sha256 === newest.sha256;
  const nPass = (d.passages || []).length; const nHelp = (d.tips || []).length + (d.cards || []).length;
  const tab = (v, label) => `<a class="btn btn-small ${view === v ? "btn-primary" : ""}" href="${lgHash(id, { ...p, view: v })}" ${view === v ? 'aria-current="page"' : ""}>${label}</a>`;
  app().innerHTML = `
    <p class="small"><a href="#/legal">← Legal</a></p>
    <div class="toolbar"><h1 class="grow">${esc(d.title)}</h1>
      ${newest ? `<button class="btn" data-legal="review" data-id="${esc(id)}" ${reviewedNewest ? "disabled" : ""} title="Record that the newest version was read for the analysis and the help">${reviewedNewest ? `Reviewed ${esc(d.reviewed.date)}` : "Mark newest version as reviewed"}</button>` : ""}</div>
    <p class="small muted">${esc(d.publisher || "")} · ${esc(d.kind)} · ${esc(d.status)}${d.url ? ` · <a href="${esc(d.url)}" target="_blank" rel="noopener">live page ↗</a>` : ""}
      ${d.reviewed && !reviewedNewest ? ` · <span class="warn-text">reviewed ${esc(d.reviewed.date)} (version ${esc(lgShort(d.reviewed.sha256))}); the newest differs: see Changes</span>` : ""}</p>
    ${!vs.length ? `<p class="muted">No versions archived. Run <code>python3 mappings/tools/fetch_legal.py --seed-history</code> once, or fetch a copy.</p>` : `
    <div class="toolbar lg-bar">${tab("text", `Text${nPass ? ` · ${nPass} passages` : ""}`)}${tab("page", "Page")}${tab("diff", "Changes")}${tab("help", `Help${nHelp ? ` · ${nHelp}` : ""}`)}
      ${view === "diff" ? `<label class="small">from <select data-legal-param="a">${verOpt(p.a || lgShort((vs[vs.length - 2] || vs[0]).sha256))}</select></label>
        <label class="small">to <select data-legal-param="b">${verOpt(p.b || lgShort(newest.sha256))}</select></label>
        ${d.reviewed && d.reviewed.sha256 !== newest.sha256 ? `<a class="btn btn-small" href="${lgHash(id, { ...p, a: lgShort(d.reviewed.sha256), b: lgShort(newest.sha256) })}">since review</a>` : ""}`
      : view === "help" ? "" : `<label class="small">version <select data-legal-param="v">${verOpt(cur)}</select></label>`}
      <span class="grow"></span><span class="small muted" id="lg-meta"></span></div>
    <div id="lg-body" class="card lg-body"><p class="muted pad">Loading…</p></div>`}`;
  if (!vs.length) return;
  const body = $("#lg-body");
  try {
    if (view === "help") {
      body.innerHTML = `<div class="card-body"><p class="small muted">Help about this document for idat's help panel (exported to help.json → documents).
        Cite a highlighted clause with the passage field (<span class="mono">${esc(id)}#…</span>), so the card links to it.</p>${helpSectionBody(d)}</div>`;
      return;
    }
    if (view === "page") {
      body.innerHTML = `<iframe class="lg-frame" sandbox="allow-same-origin" title="Archived page of ${esc(d.title)}"
        src="/api/legal/page?id=${encodeURIComponent(id)}&version=${encodeURIComponent(cur)}"></iframe>
        <p class="small muted pad">The page as it was captured; its scripts don't run. Passages are highlighted where their wording is found. Without a page copy the PDF is shown.</p>`;
      const frame = body.querySelector("iframe");
      frame.addEventListener("load", () => lgMarkFrame(frame, d.passages || []));
      return;
    }
    if (view === "diff") {
      const a = p.a || lgShort((vs[vs.length - 2] || vs[0]).sha256); const b = p.b || lgShort(newest.sha256);
      const r = await liveFetch(`/api/legal/diff?id=${encodeURIComponent(id)}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      $("#lg-meta").textContent = `${r.changed} changed lines`;
      body.innerHTML = lgDiffHtml(r.rows);
      return;
    }
    const r = await liveFetch(`/api/legal/doc?id=${encodeURIComponent(id)}&version=${encodeURIComponent(cur)}`);
    $("#lg-meta").textContent = `${r.version.retrieved} · ${r.version.source} · SHA-256 ${lgShort(r.version.sha256)}`;
    const an = (d.passages || []).length ? (await livePost("/api/legal/anchor", { id, version: cur, passages: d.passages })).anchors : {};
    LG.doc = { d, text: r.text, sha: r.version.sha256, anchors: an };
    body.innerHTML = `<div class="lg-split"><div class="lg-text lg-flow" id="lg-textbox">${lgMarkedText(r.text, d.passages || [], an)}</div>
      <aside class="lg-side"><div class="toolbar"><button class="btn btn-small btn-primary" data-legal="highlight" id="lg-hl" disabled
        title="Select text in the document first">Highlight selection</button><span class="small muted">select a clause, then highlight it</span></div>
        <div id="lg-passages">${lgPassagesHtml(d, an)}</div></aside></div>`;
    const focus = params.get("p");
    if (focus) document.getElementById(`pg-${focus}`)?.scrollIntoView({ block: "center" });
  } catch (e) {
    body.innerHTML = `<p class="err-text pad">${esc(e.message)}</p>`;
  }
}

function lgDiffHtml(rows) {
  if (!rows.some((r) => r.t !== "=")) return `<p class="muted pad">The two versions have the same text.</p>`;
  // unchanged runs are folded down to two lines of context on each side
  const keep = rows.map((r) => r.t !== "=");
  const show = rows.map((_, i) => [-2, -1, 0, 1, 2].some((k) => keep[i + k]));
  const out = []; let fold = [];
  const flush = () => {
    if (fold.length) out.push(`<details class="lg-fold"><summary class="small muted">${fold.length} unchanged lines</summary>${fold.join("")}</details>`);
    fold = [];
  };
  rows.forEach((r, i) => {
    const html = r.t === "=" ? `<p class="lg-eq">${esc(r.a) || "&nbsp;"}</p>`
      : r.t === "-" ? `<p class="lg-del"><del>${esc(r.a) || "&nbsp;"}</del></p>`
      : r.t === "+" ? `<p class="lg-ins"><ins>${esc(r.b) || "&nbsp;"}</ins></p>`
      : `<p class="lg-mod">${r.w.map(([o, t]) => (o === "=" ? esc(t) : o === "-" ? `<del>${esc(t)}</del>` : `<ins>${esc(t)}</ins>`)).join("")}</p>`;
    if (show[i]) { flush(); out.push(html); } else fold.push(html);
  });
  flush();
  return `<div class="lg-text lg-diff">${out.join("")}</div>`;
}

/* ---------- passages ---------- */
const lgStatusBadge = (a) => (!a ? `<span class="badge">not checked</span>` : a.status === "ok" ? `<span class="badge success">found</span>`
  : a.status === "changed" ? `<span class="badge warning" title="similarity ${a.similarity}">wording changed</span>` : `<span class="badge danger">missing</span>`);

function lgMarkedText(text, passages, anchors) {
  const ranges = passages.map((p) => ({ p, a: anchors[p.id] })).filter((x) => x.a && x.a.status !== "missing").sort((x, y) => x.a.start - y.a.start);
  let out = ""; let at = 0;
  for (const { p, a } of ranges) {
    if (a.start < at) continue;  // overlapping passages: the first one is marked
    out += esc(text.slice(at, a.start)) + `<mark id="pg-${esc(p.id)}" class="lg-mark ${a.status === "changed" ? "lg-mark-changed" : ""} ${p.rating ? `lg-${esc(p.rating)}` : ""}"
      title="${esc(p.label || p.id)}${p.issue ? ` · ${esc(PASSAGE_ISSUES[p.issue] || p.issue)}` : ""}${p.rating ? ` · ${esc(p.rating)}` : ""}">${esc(text.slice(a.start, a.end))}</mark>`;
    at = a.end;
  }
  return out + esc(text.slice(at));
}

// legal-analysis.md section 4 (tools/passages.py ISSUES)
const PASSAGE_ISSUES = { qualification: "Qualification criteria", access: "Access method, clean rooms, downloading", use: "Use restrictions",
  monitoring: "Monitoring, suspension, termination", rates: "Rates and quotas", scraping: "Scraping", sharing: "Onward sharing, replication, regulators",
  "data-management": "Data management: refresh, retention, security", procedural: "Procedural duties", publication: "Publication",
  liability: "Indemnity and liability", changes: "Changes to the terms", "governing-law": "Governing law and venue", costs: "Costs, personal accounts and opt-ins" };

function lgPassagesHtml(d, anchors) {
  const ps = d.passages || [];
  if (!ps.length) return `<p class="small muted">No passages yet.</p>`;
  const cited = lgCitedBy();
  return ps.map((p, i) => { const o = reg(p); const a = anchors[p.id];
    const by = cited.get(`${d.id}#${p.id}`) || [];
    return `<div class="lg-passage" id="pe-${esc(p.id)}">
      <div class="edit-row"><a href="#pg-${esc(p.id)}" data-legal="jump" data-pid="${esc(p.id)}" class="mono small">${esc(p.id)}</a> ${lgStatusBadge(a)}
        ${p.suggested ? `<span class="badge warning" title="${esc(p.origin || "")}">suggestion</span><button class="btn btn-small" data-legal="passage-accept" data-i="${i}">Accept</button>` : ""}
        <span class="grow" style="flex:1"></span><button class="btn btn-small btn-ghost" data-legal="passage-del" data-i="${i}" aria-label="Delete passage">×</button></div>
      <input style="width:100%" data-o="${o}" data-f="label" value="${esc(p.label || "")}" placeholder="label, e.g. Data refresh every 30 days" aria-label="Label">
      <blockquote class="small">${esc(p.quote.slice(0, 400))}${p.quote.length > 400 ? "…" : ""}</blockquote>
      ${a && a.status === "changed" ? `<div class="small warn-text">Now reads: ${esc(a.found.slice(0, 300))}</div>` : ""}
      <div class="edit-row small"><select data-o="${o}" data-f="issue" aria-label="Issue"><option value="">issue…</option>${Object.entries(PASSAGE_ISSUES).map(([k, v]) => `<option value="${k}" ${p.issue === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
        <select data-o="${o}" data-f="rating" aria-label="Rating" title="legal-analysis.md: within / beyond what Art. 40(12) and the GDPR require, or unclear"><option value="">rating…</option>${["within", "beyond", "unclear"].map((r) => `<option ${p.rating === r ? "selected" : ""}>${r}</option>`).join("")}</select></div>
      <input class="mono small" style="width:100%" list="main-keys" data-legal-input="relevant" data-i="${i}" value="${esc((p.relevant_to || []).join(", "))}" placeholder="relevant to MAIN questions (comma-separated keys)" aria-label="Relevant to MAIN questions">
      <textarea rows="2" class="small" style="width:100%" data-o="${o}" data-f="note" placeholder="note" aria-label="Note">${esc(p.note || "")}</textarea>
      ${by.length ? `<div class="small muted">cited by ${by.map((x) => `<a href="${x.href}">${esc(x.label)}</a>`).join(", ")}</div>` : ""}</div>`; }).join("");
}

// tips and cards citing each passage: "<doc>#<id>" → [{label, href}]
function lgCitedBy() {
  const out = new Map();
  const add = (x, label, href) => { if (x.passage) { if (!out.has(x.passage)) out.set(x.passage, []); out.get(x.passage).push({ label, href }); } };
  for (const m of mains()) for (const x of [...(m.tips || []), ...(m.cards || [])]) add(x, `MAIN ${m.key}`, `#/main/${encodeURIComponent(m.key)}`);
  for (const st of flowSteps()) for (const x of [...(st.tips || []), ...(st.cards || [])]) add(x, `section ${st.key}`, "#/flow");
  for (const d of legalDocs()) for (const x of [...(d.tips || []), ...(d.cards || [])]) add(x, `help on ${d.id}`, `#/legal/${encodeURIComponent(d.id)}?view=help`);
  return out;
}

function lgSelection() {
  const box = $("#lg-textbox"); const sel = window.getSelection();
  if (!box || !sel || sel.isCollapsed || !sel.rangeCount) return null;
  const r = sel.getRangeAt(0);
  if (!box.contains(r.startContainer) || !box.contains(r.endContainer)) return null;
  const pre = document.createRange(); pre.selectNodeContents(box); pre.setEnd(r.startContainer, r.startOffset);
  let start = pre.toString().length; let end = start + r.toString().length;
  const t = LG.doc.text;
  while (start < end && /\s/.test(t[start])) start++;
  while (end > start && /\s/.test(t[end - 1])) end--;
  return end - start >= 3 ? { start, end } : null;
}
document.addEventListener("selectionchange", () => { const b = $("#lg-hl"); if (b) b.disabled = !lgSelection(); });

function lgSlug(s) { return (s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48)) || "passage"; }

/* Mark passages in the archived page: its text differs from the extracted copy in whitespace only, so both are
   compared with runs of whitespace collapsed. CSS Custom Highlight API: no change to the page's DOM. */
function lgMarkFrame(frame, passages) {
  const doc = frame.contentDocument; const win = frame.contentWindow;
  if (!doc || !doc.body || !win.CSS || !win.CSS.highlights || !passages.length) return;
  const map = []; let flat = ""; let lastSpace = true;
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const t = n.nodeValue;
    for (let i = 0; i < t.length; i++) {
      const sp = /\s/.test(t[i]);
      if (sp && lastSpace) continue;
      flat += sp ? " " : t[i]; map.push([n, i]); lastSpace = sp;
    }
  }
  const ranges = [];
  for (const p of passages) {
    const q = p.quote.replace(/\s+/g, " ").trim();
    const at = flat.indexOf(q);
    if (at < 0) continue;
    const r = doc.createRange(); const [sn, so] = map[at]; const [en, eo] = map[at + q.length - 1];
    r.setStart(sn, so); r.setEnd(en, eo + 1); ranges.push(r);
  }
  if (!ranges.length) return;
  win.CSS.highlights.set("idat-passages", new win.Highlight(...ranges));
  const style = doc.createElement("style"); style.textContent = "::highlight(idat-passages) { background: #FDE68A; color: inherit; }";
  doc.head.appendChild(style);
  ranges[0].startContainer.parentElement?.scrollIntoView({ block: "center" });
}

/* ---------- handover preview (stage 5: consent stays on the platform) ----------
   What idat's Terms step and handover checklist would show for one platform, from the same data as the export
   (legal.json "handover", help.json documents): the platform's help on its documents, the clauses by issue (rated
   "beyond" first), and what the researcher will be asked on the platform's form. */
function lgHandoverHtml(slug) {
  const withItems = platforms().filter((p) => p.questions.some((q) => q.resolution === "on-platform"));
  const pick = `<label class="small">platform <select data-legal-param="handover"><option value="">choose…</option>${withItems.map((p) =>
    `<option value="${esc(p.slug)}" ${p.slug === slug ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></label>`;
  const head = `<h2>Handover preview</h2><p class="small muted">How idat would prepare a researcher for the platform's own form: nothing here is
    collected or sent. A preview of the export (legal.json “handover”), for the Terms step that idat doesn't have yet.</p><div class="toolbar">${pick}</div>`;
  const p = withItems.find((x) => x.slug === slug);
  if (!p) return `<div class="card"><div class="card-body">${head}</div></div>`;
  const qs = p.questions.filter((q) => q.resolution === "on-platform");
  const docIds = [...new Set(qs.flatMap((q) => (q.consents || []).flatMap((c) => c.docs || [])))];
  const docs = docIds.map(docById).filter(Boolean);
  const rank = { beyond: 0, unclear: 1, within: 2 };
  const ps = docs.flatMap((d) => (d.passages || []).filter((x) => !x.suggested).map((x) => ({ d, x })))
    .sort((a, b) => (rank[a.x.rating] ?? 3) - (rank[b.x.rating] ?? 3));
  const byIssue = new Map();
  for (const e of ps) { const k = e.x.issue || ""; if (!byIssue.has(k)) byIssue.set(k, []); byIssue.get(k).push(e); }
  const cards = docs.flatMap((d) => (d.cards || []).filter((c) => !c.suggested && (!c.platform || c.platform === p.slug)));
  const pending = docs.reduce((n, d) => n + (d.passages || []).filter((x) => x.suggested).length + (d.cards || []).filter((c) => c.suggested).length, 0);
  const rate = (r) => (r ? `<span class="badge ${r === "beyond" ? "danger" : r === "within" ? "success" : "warning"}">${esc(r)}</span>` : "");
  return `<div class="card"><div class="card-body">${head}
    <h3>Terms: ${esc(p.name)}</h3>
    ${pending ? `<p class="small warn-text">${pending} suggested passages and cards on these documents aren't shown until accepted.</p>` : ""}
    <div class="small"><strong>Documents:</strong> ${docs.map((d) => `<a href="#/legal/${encodeURIComponent(d.id)}">${esc(d.title)}</a>`).join(" · ") || "none recorded"}</div>
    ${cards.length ? `<ul class="small">${cards.map((c) => `<li><strong>${esc(c.tone)}</strong>: ${esc(c.body.replace(/\*\*/g, "").slice(0, 300))}</li>`).join("")}</ul>` : `<p class="small muted">No accepted help on these documents yet.</p>`}
    <h3>Key clauses</h3>
    ${ps.length ? [...byIssue].map(([k, list]) => `<div class="small"><strong>${esc(PASSAGE_ISSUES[k] || "Other")}</strong><ul>${list.map(({ d, x }) =>
      `<li>${rate(x.rating)} <a href="#/legal/${encodeURIComponent(d.id)}?p=${encodeURIComponent(x.id)}">${esc(x.label || x.id)}</a>: “${esc(x.quote.slice(0, 220))}${x.quote.length > 220 ? "…" : ""}”</li>`).join("")}</ul></div>`).join("")
      : `<p class="small muted">No accepted passages on these documents yet.</p>`}
    <h3>On ${esc(p.name)}'s form you will be asked to</h3>
    <ul class="small">${qs.flatMap((q) => (q.consents || []).map((c) => `<li>${esc(CONSENT_LABELS[c.kind] || c.kind)}${c.optional || q.required === false ? ` <span class="badge">optional</span>` : ""}: ${esc(c.text)}
      ${(c.passages || []).length ? `<div class="muted">covers: ${c.passages.map((r) => `<a href="${passageHref(r)}">${esc(passageByRef(r)?.label || r)}</a>`).join(", ")}</div>` : ""}
      <a class="muted" href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(q.key)}</a></li>`)).join("")}</ul>
  </div></div>`;
}

/* ---------- fetching new copies ---------- */
function lgFetchDialog() {
  if (S.dirty) { showDialog("<h2>Save first</h2><p>Fetching writes the new copies into ground_truth.json. Save your changes, then fetch.</p>"); return; }
  const docs = legalDocs();
  showDialog(`<h2>Fetch copies of the legal documents</h2>
    <p class="small muted">A copy whose text is new is kept as a new version in mappings/legal/history/, with the page it came from.</p>
    <fieldset class="lg-mode"><legend class="small">From</legend>
      <label class="check"><input type="radio" name="lg-mode" value="urllib" checked> the web (a plain download; pages that need JavaScript or refuse it fail)</label>
      <label class="check"><input type="radio" name="lg-mode" value="formwatch"> formwatch's latest browser captures of the documents the forms link to</label></fieldset>
    <div class="lv-dialog"><fieldset><legend>Documents <button type="button" class="btn btn-small btn-ghost" data-legal="toggle-all">all/none</button></legend>
      ${docs.map((d) => `<label class="check"><input type="checkbox" name="lg-doc" value="${esc(d.id)}" ${d.url ? "checked" : "disabled"}> ${esc(d.title)} <span class="small muted">${esc(d.id)}</span></label>`).join("")}</fieldset></div>
    <p class="small" id="lg-fetch-msg"></p>
    <div class="toolbar"><button type="button" class="btn btn-primary" data-legal="fetch-start">Fetch</button></div>`);
}

function lgProgressHtml(pr) {
  const P = pr.progress;
  if (!P) return "";
  const rows = P.platforms; const done = rows.filter((e) => !["queued", "running"].includes(e.state)).length;
  const pct = rows.length ? Math.round((100 * done) / rows.length) : 0;
  const changed = rows.filter((e) => /CHANGED|new/.test(e.detail || "")).length;
  return `<div class="card-body"><div class="lv-head"><strong>${P.state === "running" ? `Fetching: ${done} of ${rows.length}` : `Last fetch ${lvBadge(P.state)} · ${done} of ${rows.length} · ${changed} new or changed · ${esc(lvDay(P.finished))}`}</strong>
      ${P.state !== "running" ? `<button class="btn btn-small btn-ghost" data-legal="hide-progress">Hide</button>` : ""}</div>
    <div class="lv-bar lv-bar-big" role="progressbar" aria-valuemin="0" aria-valuemax="${rows.length}" aria-valuenow="${done}"><span style="width:${pct}%"></span></div>
    <div class="lv-strip">${rows.map((e) => `<i class="lv-cell ${e.state === "ok" ? (/CHANGED|new/.test(e.detail || "") ? "lv-plus" : "lv-same") : ["queued", "running"].includes(e.state) ? "lg-wait" : "lv-fail"}"
      title="${esc(`${e.name}: ${e.state}${e.detail ? ` — ${e.detail}` : ""}`)}"></i>`).join("")}</div>
    <details><summary class="small">Log</summary><pre class="lv-log">${esc(pr.log.join("\n"))}</pre></details></div>`;
}

async function lgPoll() {
  clearTimeout(LG.timer);
  let pr;
  try { pr = await liveFetch("/api/legal/progress"); } catch { return; }
  const el = $("#legal-progress");
  const running = pr.running.length > 0;
  if (el && !LG.hidden) { el.innerHTML = lgProgressHtml(pr); el.hidden = !pr.progress; }
  if (LG.lastState === "running" && !running) await lgReload();
  LG.lastState = running ? "running" : pr.progress?.state;
  if (running) LG.timer = setTimeout(lgPoll, 1000);
}

/* After a fetch: the ground truth on disk has new snapshots. Unsaved edits are refused before fetching. */
async function lgReload() {
  const res = await fetch("/api/data");
  if (!res.ok) return;
  const body = await res.json();
  if (S.dirty) { setStatus("The fetch changed ground_truth.json: reload the page to see it (your edits are not saved)", "error"); return; }
  S.data = body.data; S.mtime = body.mtime; S.live = body.live || S.live; S.legalHistory = body.legal_history || {};
  refreshCategories(); refreshDatalists(); updateIssueCount();
  setStatus("Fetched: new copies loaded");
  S.hash = null; route();
}

const LEGAL_ACTIONS = {
  "fetch-dialog": lgFetchDialog,
  highlight() {
    const sel = lgSelection(); if (!sel || !LG.doc) return;
    const { d, text, sha } = LG.doc;
    const quote = text.slice(sel.start, sel.end);
    const taken = new Set((d.passages || []).map((p) => p.id));
    const base = lgSlug(quote.split(/\s+/).slice(0, 6).join(" ")); let id = base; let n = 2;
    while (taken.has(id)) id = `${base}-${n++}`;
    d.passages ||= [];
    d.passages.push({ id, quote, prefix: text.slice(Math.max(0, sel.start - 40), sel.start), suffix: text.slice(sel.end, sel.end + 40),
      label: "", note: "", issue: "", rating: "", relevant_to: [], sha256: sha, created: new Date().toISOString().slice(0, 10) });
    window.getSelection().removeAllRanges();
    markDirty(); refreshPassageList();
    const [path, query] = location.hash.split("?"); const q = new URLSearchParams(query || ""); q.set("p", id);
    S.hash = null; location.hash = `${path}?${q}`;
    setTimeout(() => document.querySelector(`#pe-${CSS.escape(id)} input`)?.focus(), 400);
  },
  "passage-accept"(el) { const p = LG.doc.d.passages[+el.dataset.i]; delete p.suggested; markDirty(); S.hash = null; route(); },
  jump(el) { document.getElementById(`pg-${el.dataset.pid}`)?.scrollIntoView({ block: "center", behavior: "smooth" }); },
  "passage-del"(el) {
    const { d } = LG.doc; const p = d.passages[+el.dataset.i];
    const by = lgCitedBy().get(`${d.id}#${p.id}`) || [];
    if (by.length) { alert(`“${p.label || p.id}” is cited by ${by.map((x) => x.label).join(", ")}: remove those citations first.`); return; }
    if (!confirm(`Delete the passage “${p.label || p.id}”?`)) return;
    d.passages.splice(+el.dataset.i, 1); markDirty(); refreshPassageList(); S.hash = null; route();
  },
  "toggle-all"(el) {
    const boxes = [...el.closest("fieldset").querySelectorAll("input[name=lg-doc]:not(:disabled)")];
    const on = !boxes.every((b) => b.checked); boxes.forEach((b) => { b.checked = on; });
  },
  async "fetch-start"() {
    const ids = [...document.querySelectorAll("input[name=lg-doc]:checked")].map((b) => b.value);
    const mode = document.querySelector("input[name=lg-mode]:checked").value;
    try { await livePost("/api/legal/fetch", { ids, mode }); } catch (e) { $("#lg-fetch-msg").innerHTML = `<span class="err-text">${esc(e.message)}</span>`; return; }
    $("#dialog").close(); LG.hidden = false; LG.lastState = "running"; setStatus("Fetching legal documents…");
    setTimeout(lgPoll, 500);
  },
  "hide-progress"() { LG.hidden = true; const el = $("#legal-progress"); if (el) el.hidden = true; },
  review(el) {
    const d = legalDocs().find((x) => x.id === el.dataset.id); const vs = legalVersions(el.dataset.id);
    if (!d || !vs.length) return;
    d.reviewed = { sha256: vs[vs.length - 1].sha256, date: new Date().toISOString().slice(0, 10) };
    markDirty(); S.hash = null; route();
  },
};
document.addEventListener("click", (ev) => {
  const el = ev.target.closest("[data-legal]");
  if (!el) return;
  const fn = LEGAL_ACTIONS[el.dataset.legal];
  if (fn) { ev.preventDefault(); fn(el, ev); }
});
// the help editors' passage field (app.js helpEditorHtml) suggests "<doc>#<passage>" from this list
function refreshPassageList() {
  let dl = document.getElementById("passage-ids");
  if (!dl) { dl = document.createElement("datalist"); dl.id = "passage-ids"; document.body.appendChild(dl); }
  dl.innerHTML = legalDocs().flatMap((d) => (d.passages || []).map((p) => `<option value="${esc(`${d.id}#${p.id}`)}" label="${esc(`${d.title}: ${p.label || p.quote.slice(0, 60)}`)}"></option>`)).join("");
}
document.addEventListener("input", (ev) => {
  const el = ev.target.closest("[data-legal-input=relevant]");
  if (!el || !LG.doc) return;
  LG.doc.d.passages[+el.dataset.i].relevant_to = el.value.split(/[\s,;]+/).filter(Boolean);
  markDirty();
});
document.addEventListener("change", (ev) => {
  const sel = ev.target.closest("[data-legal-param]");
  if (!sel) return;
  const [path, query] = location.hash.split("?");
  const q = new URLSearchParams(query || "");
  q.set(sel.dataset.legalParam, sel.value);
  location.hash = `${path}?${q}`;
});
