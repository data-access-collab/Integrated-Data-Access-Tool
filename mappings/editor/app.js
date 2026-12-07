/* Mapping editor for mappings/ground_truth.json — vanilla JS, served by serve.py. */
"use strict";

const S = {
  data: null, mtime: null, file: "", orda: [], ordaByIri: new Map(), ordaVersion: "",
  implemented: [], enums: {}, dirty: false, reg: [], lastErrors: [],
  f: { pSearch: "", pRes: "", pTodo: false, mSearch: "" },
};
// UI state kept across reloads: closed MAIN sections (localStorage), scroll positions (sessionStorage).
const store = {
  get(area, key, fallback) { try { return JSON.parse(window[area].getItem(key)) ?? fallback; } catch { return fallback; } },
  set(area, key, value) { try { window[area].setItem(key, JSON.stringify(value)); } catch { /* private mode */ } },
};
S.closed = new Set(store.get("localStorage", "mapper.closed", []));
S.opened = new Set(store.get("localStorage", "mapper.opened", [])); // groups are folded unless opened
S.scroll = store.get("sessionStorage", "mapper.scroll", {});
// Art. 40(4) (DSA Data Access Portal) is left out of the views, counts and issues unless switched on in the top bar.
S.with404 = store.get("localStorage", "mapper.with404", false);
S.view = null; S.hash = null;

// Groups ("categories" in ground_truth.json) sort the questions in the editor (DSAQuestion.category in idat).
// The wizard's flow (sections > pages > questions, data.flow) is separate: see the Wizard flow view.
// A file without groups starts from the server's defaults.
let CAT_LABELS = {};
let CAT_HELP = {}; // group descriptions
function refreshCategories() {
  if (!(S.data.categories || []).length) S.data.categories = (S.enums.categories || []).map((k) => ({ key: k, label: (S.enums.category_labels || {})[k] || keyLabel(k), description: "", legacy: [k] }));
  S.enums.categories = S.data.categories.map((c) => c.key);
  CAT_LABELS = withFallback(Object.fromEntries(S.data.categories.map((c) => [c.key, c.label || keyLabel(c.key)])), S.enums.categories);
  CAT_HELP = Object.fromEntries(S.data.categories.filter((c) => c.description).map((c) => [c.key, c.description]));
  // wizard sections: at least one page each, help lists present
  for (const st of flowSteps()) {
    if (!Array.isArray(st.pages) || !st.pages.length) st.pages = [{ title: "", questions: [] }];
    for (const pg of st.pages) pg.questions ||= [];
    st.tips ||= []; st.cards ||= [];
  }
}

/* ---------- prefill: answers idat takes from the researcher profile or the selected affiliation ---------- */
// The fields are data (S.data.profile_fields, edited in the Profile view); a prefill refers to "<scope>.<key>".
const profileFields = () => (S.data.profile_fields ||= []);
const fieldId = (f) => `${f.scope}.${f.key}`;
const prefillSources = () => Object.fromEntries(profileFields().map((f) => [fieldId(f), f]));
const prefillUsers = (id) => mains().filter((m) => m.prefill === id);
const prefillLabel = (k) => { const s = prefillSources()[k]; return s ? `${(S.enums.prefill_scopes || {})[s.scope] || s.scope} › ${s.label}${s.same_as ? `, or the primary affiliation's ${sameAsLabel(s)} while “Same as institution” is on` : ""}` : k; };
// a profile field with "same_as" falls back to that field of the researcher's primary affiliation
// (their main institution) unless they specify otherwise; one switch per "same_as_toggle"
const sameAsUsers = (id) => profileFields().filter((x) => x.same_as === id);
const sameAsLabel = (f) => { const t = prefillSources()[f.same_as]; return t ? t.label : f.same_as; };
function prefillBadge(m) {
  if (!m.prefill) return "";
  const s = prefillSources()[m.prefill];
  return `<span class="badge ${m.prefill_suggested ? "warning" : "info"}" title="prefilled from ${esc(prefillLabel(m.prefill))}${m.prefill_suggested ? " (suggestion)" : ""}${s && !s.in_idat ? "; not in idat's models yet" : ""}">↺ ${esc(s ? s.scope : m.prefill)}</span>`;
}
/* ---------- "Show only when": a MAIN question asked only while others have given values ----------
   On the dependent question: one condition, "show_when": {"question": "collab-binary", "values": ["Yes"]}, or several,
   {"all": [conditions]} (AND) / {"any": [conditions]} (OR). An "Other" free text is the same: {"question": "org-role",
   "values": ["Other"]} on org-role-other. idat keeps the question at its own place (group, page, order) and asks it only
   while the conditions hold, requires it then and clears it otherwise; it adds condition questions no platform asks. */
const isChoice = (m) => ["selection", "multi_select"].includes(m.input_type);
// A MAIN question whose options come from each platform's form ("options_from": "platform", with platform-specific
// answers), e.g. accmod: Meta offers its MCL tools, AliExpress DataWorks or the API. idat asks it once per selected
// platform with that platform question's type and options. Art. 40(12) forms only: the portal asks it as free text.
const optsFromPlatform = (m) => !!m && m.options_from === "platform";
const optionSources = (m) => platforms12().flatMap((p) => p.questions.filter((q) => q.resolution === "mapped" && q.src.includes(m.key)).map((q) => ({ p, q })));
// the options a condition on m can test: its own, or those of all its platform questions
function mainOptions(m) {
  if (!m) return [];
  if (!optsFromPlatform(m)) return m.options || [];
  return [...new Set(optionSources(m).flatMap(({ q }) => q.options || []))];
}
const optionOwners = (m, v) => optionSources(m).filter(({ q }) => (q.options || []).includes(v)).map(({ p }) => p.name);
const isOtherLike = (opt) => /^other\b/i.test(String(opt || "").trim());
function condsOf(m) {
  const r = m && m.show_when;
  if (!r || typeof r !== "object") return [];
  if (Array.isArray(r.all)) return r.all;
  if (Array.isArray(r.any)) return r.any;
  return "question" in r ? [r] : [];
}
const matchOf = (m) => (m.show_when && Array.isArray(m.show_when.any) ? "any" : "all");
// one condition is stored in its short form
function setRule(m, match, conds) {
  if (!conds.length) { delete m.show_when; delete m.show_when_suggested; }
  else if (conds.length === 1) m.show_when = { question: conds[0].question, values: conds[0].values };
  else m.show_when = { [match]: conds.map((c) => ({ question: c.question, values: c.values })) };
}
const ruleOf = (m) => (condsOf(m).length ? m.show_when : null);
const firstQ = (m) => (condsOf(m)[0] || {}).question;
const controllerOf = (m) => (ruleOf(m) ? mainByKey(firstQ(m)) : null);
// shown under `key` (its first condition) / depending on `key` in any condition
const dependentsOf = (key) => mains().filter((x) => firstQ(x) === key);
const usersOf = (key) => mains().filter((x) => condsOf(x).some((c) => c.question === key));
function dependentTree(key, seen = new Set([key])) {
  return dependentsOf(key).filter((x) => !seen.has(x.key)).flatMap((x) => { seen.add(x.key); return [x, ...dependentTree(x.key, seen)]; });
}
const condText = (c) => `${c.question} is ${(c.values || []).map((v) => `“${v}”`).join(" or ")}`;
const ruleText = (m) => condsOf(m).map(condText).join(matchOf(m) === "any" ? " OR " : " AND ");
function showLoops(m) {
  const pending = [m.key]; const seen = new Set();
  while (pending.length) for (const c of condsOf(mainByKey(pending.pop()))) {
    if (c.question === m.key) return true;
    if (!seen.has(c.question)) { seen.add(c.question); pending.push(c.question); }
  }
  return false;
}
function showWhenProblems(m) {
  if (!ruleOf(m)) return [];
  const out = [];
  for (const c of condsOf(m)) {
    const q = mainByKey(c.question);
    if (!q || q === m) { out.push(`depends on “${c.question}”, which is no other MAIN question`); continue; }
    if (!(c.values || []).length) out.push(`${c.question}: no value chosen`);
    const missing = (c.values || []).filter((v) => !mainOptions(q).includes(v));
    if (missing.length) out.push(`${missing.map((v) => `“${v}”`).join(", ")} ${missing.length > 1 ? "are" : "is"} not an option of ${c.question}`);
  }
  if (showLoops(m)) out.push("loops: it depends on itself");
  return out;
}
// a new "Other" text question starts right after its choice (it can be moved like any question)
function placeAfter(dep, c) {
  const all = mains(); all.splice(all.indexOf(dep), 1);
  const tree = new Set(dependentTree(c.key)); let at = all.indexOf(c) + 1;
  while (at < all.length && tree.has(all[at])) at++;
  all.splice(at, 0, dep);
  dep.category = c.category; dep.edited = true;
  const where = placeOf(c.key); if (!where) return;
  let k = where.i + 1; while (k < where.pg.questions.length && tree.has(mainByKey(where.pg.questions[k].key))) k++;
  placeOn(dep.key, where.pg, k);
}
// Platform questions that get nothing when idat hides their answer: the platform asks the dependent question but
// not every question of its conditions (idat adds those, and an answer there can hide the dependent).
function fillGaps(m) {
  const qs = condsOf(m).map((c) => c.question).filter((k) => mainByKey(k)); if (!qs.length) return [];
  const out = [];
  for (const p of platforms()) {
    const mapped = p.questions.filter((q) => q.resolution === "mapped");
    const missing = qs.filter((k) => !mapped.some((q) => q.src.includes(k)));
    if (!missing.length) continue;
    for (const q of mapped) if (q.src.includes(m.key) && !(m.when_hidden || "").trim() && !((q.when_hidden || {})[m.key] || "").trim()) out.push({ p, q, missing });
  }
  return out;
}
const fillGapText = (m, { p, q, missing }) => `${p.name} ${q.key} ← ${m.key}: ${p.name} does not ask ${missing.join(", ")}. Unless ${ruleText(m)}, idat sends nothing for ${m.key}: set “When not asked, send” on ${m.key}, or on this platform question${q.operation ? ` (operation ${q.operation})` : ""}`;
// "When not asked": what a platform question receives for a MAIN source its show_when rule hid. The MAIN
// question's default applies unless the platform question overrides it ("when_hidden": {MAIN key: text}).
function whenHiddenRows(p, q, ref) {
  const rows = q.src.map(mainByKey).filter((m) => m && ruleOf(m)).map((m) => {
    const own = (q.when_hidden || {})[m.key] || ""; const gap = fillGaps(m).some((g) => g.q === q);
    return `<div class="edit-row"><span class="lbl" title="what ${esc(p.name)} receives for ${esc(m.key)} when idat does not ask it (${esc(ruleText(m))} does not hold)">If not asked</span>
      <span class="small muted">${esc(m.key)} →</span>
      <input class="grow" style="flex:1" value="${esc(own)}" data-a-input="wh" data-k="${esc(m.key)}" ${ref}
        placeholder="${esc(m.when_hidden ? `“${m.when_hidden}” (MAIN default)` : "nothing (no MAIN default)")}" aria-label="What ${esc(p.name)} receives when ${esc(m.key)} is not asked">
      ${gap && !own && !m.when_hidden ? `<span class="warn-text">gets nothing</span>` : ""}</div>`;
  });
  return rows.join("");
}
// map-options: our options (of the MAIN source) translated into the platform question's. value_map
// {ours: theirs}; "*" translates anything else, "" leaves the item out. set-value: one fixed text.
const VM_ANY = "*";
const VM_ADDED = new WeakMap(); // q -> values added in this session that have no translation yet
const vmSourceOptions = (q) => [...new Set(q.src.flatMap((k) => mainOptions(mainByKey(k))))];
function vmMissing(q) {
  const vm = q.value_map || {};
  if (VM_ANY in vm) return [];
  return vmSourceOptions(q).filter((o) => !(o in vm));
}
function valueRows(p, q, ref) {
  if (q.operation === "set-value") {
    const v = q.value || "";
    const ctl = (q.options || []).length
      ? `<select data-a-input="set-value" ${ref} aria-label="Value"><option value="">— pick —</option>${q.options.map((x) => `<option ${x === v ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`
      : `<input class="grow" style="flex:1" value="${esc(v)}" data-a-input="set-value" ${ref} placeholder="the text this question always gets" aria-label="Value">`;
    return `<div class="edit-row"><span class="lbl">Value</span>${ctl}${v ? "" : `<span class="warn-text">no value: not exported</span>`}</div>`;
  }
  if (q.operation !== "map-options") return "";
  const vm = q.value_map || {}; const target = q.options || [];
  const keys = [...new Set([...vmSourceOptions(q), ...Object.keys(vm).filter((k) => k !== VM_ANY), ...(VM_ADDED.get(q) || [])])];
  const ctl = (k) => {
    const has = k in vm; const v = vm[k];
    if (!target.length) return `<input class="grow" style="flex:1" value="${esc(v ?? "")}" data-a-input="vmap" data-k="${esc(k)}" ${ref}
      placeholder="${k === VM_ANY ? "nothing (untranslated answers fail)" : "not translated"}" aria-label="Translation of ${esc(k)}">`;
    return `<select data-a-input="vmap" data-k="${esc(k)}" ${ref} aria-label="Translation of ${esc(k)}" class="${has ? "" : "warn"}">
      <option value="\u0001" ${has ? "" : "selected"}>${k === VM_ANY ? "— nothing: untranslated answers fail —" : "— not translated —"}</option>
      <option value="" ${has && v === "" ? "selected" : ""}>(leave out)</option>
      ${target.map((x) => `<option ${has && v === x ? "selected" : ""}>${esc(x)}</option>`).join("")}
      ${has && v && !target.includes(v) ? `<option selected>${esc(v)}</option>` : ""}</select>`;
  };
  const row = (k, label) => `<tr><td>${label}</td><td>→</td><td>${ctl(k)}</td>
    <td>${k !== VM_ANY && !vmSourceOptions(q).includes(k) ? `<button type="button" class="btn btn-small btn-ghost" data-a="vmap-del" data-k="${esc(k)}" ${ref} aria-label="Remove ${esc(k)}">×</button>` : ""}</td></tr>`;
  const missing = vmMissing(q);
  return `<div class="edit-row vmap-row"><span class="lbl" title="our option → ${esc(p.name)}'s option">Translation</span>
    <div class="grow" style="flex:1"><table class="small vmap"><tbody>
      ${keys.map((k) => row(k, esc(k))).join("")}
      ${row(VM_ANY, `<span class="muted">anything else</span>`)}
    </tbody></table>
    <span class="chips"><input size="18" placeholder="add a value…" data-a-input="vmap-add" ${ref} aria-label="Add a value to translate">
      ${missing.length ? `<span class="warn-text">${missing.length} option${missing.length > 1 ? "s" : ""} not translated</span>` : ""}
      ${!keys.length ? `<span class="small muted">the MAIN source has no options: add the values it can take</span>` : ""}</span></div></div>`;
}
// options_from "platform": what each Art. 40(12) form asks, read-only (edit them on the platform question)
function platformOptionsHtml(m) {
  const rows = optionSources(m);
  const body = rows.map(({ p, q }) => `<tr><td>${esc(p.name)}</td><td><a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(q.key)}</a></td>
      <td>${esc(q.input_type)}</td><td>${q.options.length ? esc(q.options.join(" · ")) : `<span class="warn-text">${isChoice(q) ? "no options" : "not a choice: asked as " + esc(q.input_type)}</span>`}</td></tr>`).join("");
  return `<div class="field"><span>Options per platform <span class="small muted">idat asks ${esc(m.key)} once for each selected platform, with that platform question's type and options.
      Edit them on the platform question.</span></span>
    ${rows.length ? `<table class="small"><thead><tr><th>Platform</th><th>Question</th><th>Type</th><th>Options</th></tr></thead><tbody>${body}</tbody></table>`
      : `<span class="small warn-text">No Art. 40(12) platform question is mapped to ${esc(m.key)} yet.</span>`}
    ${(m.options || []).length ? `<span class="small muted">Its own options (${esc(m.options.join(" · "))}) are kept but not used.</span>` : ""}</div>`;
}
function defaultValues(m, q) {
  const opts = mainOptions(q);
  return [opts.find(isOtherLike) && m.input_type === "text" ? opts.find(isOtherLike) : opts.includes("Yes") ? "Yes" : opts[0]].filter(Boolean);
}
function showWhenFieldHtml(m, o) {
  const conds = condsOf(m); const tree = dependentTree(m.key);
  const choices = mains().filter((x) => x !== m && mainOptions(x).length && !tree.includes(x));
  const qSelect = (attrs, cur, first) => `<select ${attrs}>${first}${[...new Set([...(cur ? [cur] : []), ...choices.map((x) => x.key)])].map((k) =>
    `<option value="${esc(k)}" ${k === cur ? "selected" : ""}>${esc(k)}${mainByKey(k) ? ` — ${esc(mainByKey(k).text.slice(0, 50))}` : " (missing)"}</option>`).join("")}</select>`;
  const rows = conds.map((c, i) => { const q = mainByKey(c.question); return `<div class="edit-row">
      <span class="small muted" style="min-width:2.5em">${i === 0 ? "when" : matchOf(m) === "any" ? "or" : "and"}</span>
      ${qSelect(`data-a-input="sw-question" data-o="${o}" data-i="${i}" aria-label="Condition ${i + 1}: question"`, c.question, "")}
      ${q ? `<span>is</span>${[...new Set([...mainOptions(q), ...(c.values || [])])].map((v) => `<label class="small"><input type="checkbox" data-a-input="sw-value" data-o="${o}" data-i="${i}" value="${esc(v)}" ${(c.values || []).includes(v) ? "checked" : ""}> ${esc(v)}${optsFromPlatform(q) && optionOwners(q, v).length ? ` <span class="muted">(${esc(optionOwners(q, v).join(", "))})</span>` : ""}</label>`).join("")}
        <a class="small" href="#/main/${encodeURIComponent(c.question)}">open</a>` : ""}
      <button type="button" class="btn btn-small btn-ghost" data-a="sw-del" data-o="${o}" data-i="${i}" aria-label="Remove condition ${i + 1}">×</button></div>`; }).join("");
  const probs = showWhenProblems(m); const gaps = fillGaps(m); const deps = usersOf(m.key);
  const otherOpt = isChoice(m) ? (m.options || []).find(isOtherLike) : null;
  const otherDone = otherOpt && deps.some((x) => x.input_type === "text" && condsOf(x).some((c) => c.question === m.key && (c.values || []).includes(otherOpt)));
  return `<div class="field"><span>Show only when <span class="small muted">idat asks this question only while the conditions hold, at its own place (group, page, order); required then, cleared otherwise. idat adds condition questions that no selected platform asks.</span></span>
    ${conds.length > 1 ? `<div class="edit-row"><select data-a-input="sw-match" data-o="${o}" aria-label="Combine conditions"><option value="all" ${matchOf(m) === "all" ? "selected" : ""}>all conditions hold (AND)</option><option value="any" ${matchOf(m) === "any" ? "selected" : ""}>any condition holds (OR)</option></select></div>` : ""}
    ${rows}
    ${conds.length ? `<div class="edit-row"><span class="small muted" style="min-width:2.5em">else</span>
      <label class="small grow" style="flex:1">When not asked, send <input style="width:60%" data-o="${o}" data-f="when_hidden" data-rerender="view" value="${esc(m.when_hidden || "")}" placeholder="nothing — e.g. No collaborations are planned" aria-label="When not asked, send"></label>
      <span class="small muted">to every platform that maps it, unless its platform question sets its own</span></div>` : ""}
    <div class="edit-row">
      ${qSelect(`data-a-input="sw-add" data-o="${o}" aria-label="Add a condition"`, "", `<option value="">${conds.length ? "+ condition on…" : "always asked; + condition on…"}</option>`)}
      ${ruleOf(m) && m.show_when_suggested ? `<span class="badge warning">suggestion</span><button type="button" class="btn btn-small" data-a="sw-accept" data-o="${o}">Accept</button><button type="button" class="btn btn-small" data-a="sw-reject" data-o="${o}">Reject</button>` : ""}
    </div>
    ${probs.map((x) => `<span class="small error-text">${esc(x)}</span>`).join("")}
    ${gaps.length ? `<div class="small warn-text">${gaps.map((g) => esc(fillGapText(m, g))).join("<br>")}</div>` : ""}
    ${deps.length ? `<span class="small muted">Depend on this one: ${deps.map((x) => `<a href="#/main/${encodeURIComponent(x.key)}">${esc(x.key)}</a> (${esc(ruleText(x))}${x.show_when_suggested ? ", suggested" : ""})`).join(", ")}</span>` : ""}
    ${otherOpt && !otherDone ? `<div class="edit-row small"><button type="button" class="btn btn-small" data-a="other-link" data-o="${o}">“${esc(otherOpt)}” opens a text field</button><span class="warn-text">this question offers “${esc(otherOpt)}” but asks for no text</span></div>` : ""}
  </div>`;
}

function prefillFieldHtml(m, o) {
  const src = prefillSources();
  const scopes = S.enums.prefill_scopes || {};
  if (!Object.keys(scopes).length) return `<p class="small warn-text">Prefill unavailable: restart the editor server (<code>just mapping-editor</code>).</p>`;
  const groups = Object.keys(scopes).map((sc) => `<optgroup label="${esc(scopes[sc])}">${Object.entries(src).filter(([, s]) => s.scope === sc).map(([k, s]) =>
    `<option value="${esc(k)}" ${m.prefill === k ? "selected" : ""}>${esc(s.label)}${s.in_idat ? "" : " (planned)"}</option>`).join("")}</optgroup>`).join("");
  const cur = src[m.prefill];
  return `<div class="edit-row"><label class="field" style="flex:1">Prefill from <span class="small muted">(idat fills the answer if the researcher has this in their profile; they can still change it)</span>
      <select data-o="${o}" data-f="prefill" data-rerender="view"><option value="" ${m.prefill ? "" : "selected"}>nothing: always asked</option>${groups}
        ${m.prefill && !cur ? `<option selected>${esc(m.prefill)} (unknown)</option>` : ""}</select></label>
    ${m.prefill_suggested ? `<span class="badge warning">suggestion</span><button type="button" class="btn btn-small" data-a="prefill-accept" data-o="${o}">Accept</button><button type="button" class="btn btn-small" data-a="prefill-reject" data-o="${o}">Reject</button>` : ""}
    ${cur && !cur.in_idat ? `<span class="small warn-text">not in idat's models yet</span>` : ""}
    ${m.prefill ? "" : `<button type="button" class="btn btn-small btn-ghost" data-a="pf-from-main" data-o="${o}" title="Create a profile field for this question and prefill from it">+ new profile field from this</button>`}
    <a class="small" href="#/profile">edit profile fields</a></div>`;
}

/* ---------- groups and the wizard flow ---------- */
// Groups sort questions in the editor. The wizard flow (data.flow) is its own list of sections (the wizard sidebar), each
// with pages that list MAIN questions from any group, in order, with their width. A MAIN question is on at most one page.
const catByKey = (k) => S.data.categories.find((c) => c.key === k);
// width on the page: a 6-column grid filled row by row (full 6, half 3, third 2); absent = full
const WIDTHS = { full: { cols: 6, label: "full width" }, half: { cols: 3, label: "½" }, third: { cols: 2, label: "⅓" } };
const flowSteps = () => (S.data.flow ||= []);
const stepByKey = (k) => flowSteps().find((st) => st.key === k);
const widthOf = (e) => (e && e.width in WIDTHS ? e.width : "full");
// where a MAIN question is in the flow: {st, pg, pi (page index), i (position on the page), e (its entry)}, or null
function placeOf(key) {
  for (const st of flowSteps()) for (const [pi, pg] of st.pages.entries()) {
    const i = pg.questions.findIndex((e) => e.key === key);
    if (i >= 0) return { st, pg, pi, i, e: pg.questions[i] };
  }
  return null;
}
const placeText = (at) => (at ? `${at.st.label || at.st.key}${at.st.pages.length > 1 ? `, page ${at.pi + 1}` : ""}` : "");
function unplace(key) { const at = placeOf(key); if (at) at.pg.questions.splice(at.i, 1); return at; }
// put a MAIN question on a page at position i (default: the end); it leaves its old place and keeps its width
function placeOn(key, pg, i = pg.questions.length) {
  const old = unplace(key);
  pg.questions.splice(Math.min(i, pg.questions.length), 0, { key, ...(old && widthOf(old.e) !== "full" ? { width: old.e.width } : {}) });
}
const groupMembers = (key) => mains().filter((m) => m.category === key);
// move m into a group: after the group's last member in main_questions (the wizard flow is not touched)
function placeInGroup(m, key) {
  const all = mains(); all.splice(all.indexOf(m), 1);
  const members = all.filter((x) => x.category === key);
  all.splice(members.length ? all.indexOf(members[members.length - 1]) + 1 : all.length, 0, m);
  m.category = key; m.edited = true;
}
const catHelpHtml = (cat) => (CAT_HELP[cat] ? `<span class="small muted cat-help">${esc(CAT_HELP[cat])}</span>` : "");
const keyLabel = (k) => { const t = String(k || "").replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
function withFallback(labels, keys) {
  return new Proxy(labels, { get: (o, k) => (typeof k === "string" && !(k in o) && keys.includes(k) ? keyLabel(k) : o[k]) });
}
// MAIN "granularity": whether answers can differ per platform (not the hierarchy: that is "parent")
const GRAN_LABELS = { general: "one answer for all platforms", "platform-specific": "platform-specific: an answer per platform" };
const RES_LABELS = { mapped: "Mapped", "platform-specific": "Platform-specific", "not-needed": "Not needed", open: "Open", "on-platform": "On the platform" };
const RES_COLORS = { mapped: "var(--info)", "platform-specific": "var(--warning)", "not-needed": "var(--border-strong)", open: "var(--danger)", "on-platform": "var(--success)" };
const KEY_RE = /^[a-z0-9][a-z0-9-]*$/i;
const REL_LABELS = { same: "same level", coarser: "broader (composed)", finer: "more detailed" };
const ROUTE_LABELS = { "art40-12": "Art. 40(12) platform forms", "art40-4": "Art. 40(4) DSA Data Access Portal" };

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const app = () => $("#app");

/* ---------- object registry: data-o="<id>" points at a data object ---------- */
function reg(obj) { S.reg.push(obj); return S.reg.length - 1; }

/* ---------- data helpers ---------- */
const mains = () => S.data.main_questions;
const platforms = () => S.data.platforms;
const ops = () => S.data.operations;
const mainByKey = (k) => mains().find((m) => m.key === k);
const platformBySlug = (s) => platforms().find((p) => p.slug === s);
const isImplemented = (op) => S.implemented.includes(op);
const routeOf = (p) => p.route || "art40-12";
const platforms12 = () => platforms().filter((p) => routeOf(p) === "art40-12");
// platforms shown in the views and counted: Art. 40(12) first, then Art. 40(4) if switched on
const shownPlatforms = () => (S.with404 ? platforms() : platforms12());
const orderedPlatforms = () => [...platforms12(), ...shownPlatforms().filter((p) => routeOf(p) !== "art40-12")];
const childrenOf = (key) => mains().filter((m) => m.parent === key);
function descendants(key, seen = new Set()) {
  for (const c of childrenOf(key)) if (!seen.has(c.key)) { seen.add(c.key); descendants(c.key, seen); }
  return seen;
}
function ancestors(m) {
  const out = []; let cur = m;
  while (cur && cur.parent && !out.includes(cur.parent)) { out.push(cur.parent); cur = mainByKey(cur.parent); }
  return out;
}
const checklistItems = () => (S.data.checklists || []).flatMap((c) => c.items.map((i) => ({ ...i, list: c })));
const checklistItem = (id) => checklistItems().find((i) => i.id === id);
function touch(q) { if (q && "decided_by" in q) q.decided_by = "editor"; }
function relBadge(q) {
  const r = q.relation || "same";
  return r === "same" ? "" : `<span class="badge ${r === "finer" ? "danger" : "warning"}" title="granularity relative to the MAIN question(s)">${esc(REL_LABELS[r])}</span>`;
}
/* ---------- lists (one entry per collaborator, funding source …) ---------- */
// A list is a MAIN question with input_type "list"; its "card" is laid out like a wizard page
// ({title, description, add_label, min, max, questions: [{key, width}]}) and asked once per entry with
// an "Add …" button. The card's questions are its ITEMS. A platform question mapped to a list has
// q.list = {key, items: [item keys] | null (not decided), mode: "joined" | "per-item", min, max}.
const isList = (m) => !!m && m.input_type === "list";
const listItems = (m) => ((m && m.card && m.card.questions) || []).map((e) => e.key);
// Figma 03.7 (Form / Item Block): one fold per entry, headed by its number and its name (the answers of
// name_from joined, "2 Jonas Berg"); "noun" words "Add researcher", "3 of 9 researchers", "Remove this researcher"
const newCard = () => ({ name_from: [], noun: "entry", add_label: "Add entry", description: "", min: 0, max: null, questions: [] });
// itemFields() describes a list's items for the per-item pickers; "like" is the item itself,
// so a platform question that needs an item counts as a use of it
const itemFields = (key) => listItems(mainByKey(key)).map((k) => { const x = mainByKey(k); return { key: k, label: x ? x.text : k, input_type: x?.input_type || "text", like: k }; });
const listOf = (key) => mains().find((x) => listItems(x).includes(key)) || null;
const listQ = (q, key) => (q.list && q.list.key === key ? q.list : null);
const chosenFields = (q, key) => listQ(q, key)?.items ?? null; // null: not decided yet
// keep q.list in step with q.src: a list source gets an (undecided) list entry, a removed one loses it
function syncList(q) {
  const lk = q.src.find((k) => isList(mainByKey(k)));
  if (q.list && !q.src.includes(q.list.key)) delete q.list;
  if (!q.list && lk && q.src.length === 1) q.list = { key: lk, items: null, mode: "joined" };
}
/* ---------- display conditions of a platform question ("Shown if", all must hold) ---------- */
// {question_id, operator, value}: value is a string, a list for in/not_in and "" for answered/empty.
// Keep in step with tools/gt.py (CONDITION_OPS) and idat's dsa40_form_handler/schema.py (Operator).
const COND_OPS = { eq: "==", neq: "!=", in: "is one of", not_in: "is none of", contains: "includes",
  not_contains: "doesn't include", answered: "is answered", empty: "is empty" };
const condList = (op) => op === "in" || op === "not_in";
const condNoValue = (op) => op === "answered" || op === "empty";
// the value in the shape an operator needs, keeping what fits ("a" ↔ ["a"])
function condValueFor(op, v) {
  if (condNoValue(op)) return "";
  if (condList(op)) return Array.isArray(v) ? v : String(v ?? "").split(";").map((x) => x.trim()).filter(Boolean);
  return Array.isArray(v) ? (v[0] ?? "") : (v ?? "");
}
const condValueText = (c) => (condNoValue(c.operator) ? "" : condList(c.operator) ? (c.value || []).join(" | ") : c.value);
const pcondText = (c) => `${c.question_id} ${COND_OPS[c.operator] || c.operator}${condNoValue(c.operator) ? "" : ` ${condValueText(c)}`}`;
// one part of a workbook condition ("G23 includes 'Government agencies'", "TU7==University; NGO", "B13==Yes")
function parseCondPart(part) {
  const unq = (x) => x.trim().replace(/^['"]|['"]$/g, "").trim();
  let m = part.match(/^\(?\s*([\w-]+)\s+(does not include|doesn't include|not includes|includes|contains)\s+(.+?)\)?\s*$/i);
  if (m) return { question_id: m[1], operator: /not|n't/i.test(m[2]) ? "not_contains" : "contains", value: unq(m[3]) };
  m = part.match(/^\(?\s*([\w-]+)\s+is\s+(not\s+)?(answered|empty)\)?\s*$/i);
  if (m) return { question_id: m[1], operator: (m[3].toLowerCase() === "answered") !== !!m[2] ? "answered" : "empty", value: "" };
  m = part.match(/^\(?\s*([\w-]+)\s*(==|!=)\s*(.+?)\)?\s*$/);
  if (!m) return null;
  const vals = m[3].split(";").map(unq).filter(Boolean);
  if (vals.length > 1) return { question_id: m[1], operator: m[2] === "!=" ? "not_in" : "in", value: vals };
  return { question_id: m[1], operator: m[2] === "!=" ? "neq" : "eq", value: unq(m[3]) };
}
const condParts = (raw) => (raw || "").replace(/^\s*if\s+/i, "").split(/\s*(?:&&|\bAND\b)\s*/).filter((x) => x.trim());
// one condition in the "Shown if" row: question, operator, value (options as a select or toggles when the question has them)
function condHtml(p, q, c, i, ref) {
  const a = `data-a-input="cond" data-o="${reg(c)}" data-q="${reg(q)}" data-p="${reg(p)}"`;
  const target = p.questions.find((x) => x.key === c.question_id);
  const opts = (target && target.options) || [];
  const qSel = `<select ${a} data-cf="question_id" aria-label="Question">${p.questions.map((x) => `<option ${x.key === c.question_id ? "selected" : ""}>${esc(x.key)}</option>`).join("")}${target ? "" : `<option selected>${esc(c.question_id)}</option>`}</select>`;
  const opSel = `<select ${a} data-cf="operator" aria-label="Operator">${Object.entries(COND_OPS).map(([k, l]) => `<option value="${k}" ${c.operator === k ? "selected" : ""}>${esc(l)}</option>`).join("")}${c.operator in COND_OPS ? "" : `<option selected>${esc(c.operator)}</option>`}</select>`;
  let val = "";
  if (condNoValue(c.operator)) val = "";
  else if (condList(c.operator)) {
    const cur = Array.isArray(c.value) ? c.value : [];
    val = opts.length
      ? `<span class="chips">${[...opts, ...cur.filter((v) => !opts.includes(v))].map((v) => `<button type="button" class="btn btn-small toggle" aria-pressed="${cur.includes(v)}" data-a="cond-val" data-v="${esc(v)}" data-o="${reg(c)}" data-q="${reg(q)}" data-p="${reg(p)}">${esc(v)}</button>`).join("")}</span>`
      : `<input ${a} data-cf="value" value="${esc(cur.join("; "))}" placeholder="a; b; c" aria-label="Values, separated by ;" size="24">`;
  } else {
    const v = Array.isArray(c.value) ? c.value.join("; ") : c.value ?? "";
    val = opts.length
      ? `<select ${a} data-cf="value" aria-label="Value"><option value="" ${v ? "" : "selected"}>— pick —</option>${[...opts, ...(v && !opts.includes(v) ? [v] : [])].map((x) => `<option ${x === v ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`
      : `<input ${a} data-cf="value" value="${esc(v)}" aria-label="Value" size="16">`;
  }
  const multi = target && target.input_type === "multi_select";
  const hint = target && ["contains", "not_contains"].includes(c.operator) && !multi ? `<span class="warn-text small">“includes” is for multi-select answers</span>`
    : multi && ["eq", "neq"].includes(c.operator) ? `<span class="warn-text small">multi-select: use “includes”</span>`
    : condList(c.operator) && !(c.value || []).length ? `<span class="warn-text small">pick at least one value</span>` : "";
  return `<span class="cond">${qSel} ${opSel} ${val} ${hint}
    <button type="button" class="btn btn-small btn-ghost" data-a="cond-del" data-i="${i}" ${ref} aria-label="Remove condition">×</button></span>`;
}
/* ---------- parts of a composite (tom-general › tom-security …) ---------- */
// A platform question takes a composite MAIN question whole (src has tom-general) or only some of its narrower
// questions (src has tom-security, tom-confidentiality). The Parts row rewrites q.src; nothing else is stored.
// Entry questions of a list are not parts: the List row picks those.
const rootOf = (key) => { const a = ancestors(mainByKey(key)); return a.length ? a[a.length - 1] : key; };
const partsOf = (key) => [...descendants(key)].filter((k) => !listOf(k));
const coveredBy = (q, key) => ancestors(mainByKey(key)).find((a) => q.src.includes(a)) || null;
// the composites q.src takes from, by their top-most question
function partGroups(q) {
  const roots = [];
  for (const k of q.src) {
    const m = mainByKey(k); if (!m || isList(m) || listOf(k)) continue;
    const r = rootOf(k);
    if (!roots.includes(r) && !isList(mainByKey(r)) && partsOf(r).length) roots.push(r);
  }
  return roots;
}
const groupOf = (root) => new Set([root, ...descendants(root)]);
// take the composite whole again: its parts in src give way to the root, at the first one's place
function takeWhole(q, root) {
  const g = groupOf(root); const at = q.src.findIndex((k) => g.has(k));
  q.src = q.src.filter((k) => !g.has(k));
  q.src.splice(at < 0 ? q.src.length : at, 0, root);
}
// tick or untick one part: unticking the last part takes the composite whole again; ticking a part
// of a broader pick (tom-general, tom-data-storage) narrows that pick to the part
function togglePart(q, root, key) {
  const g = groupOf(root); const below = descendants(key);
  if (q.src.includes(key)) {
    const at = q.src.indexOf(key); q.src.splice(at, 1);
    if (!q.src.some((k) => g.has(k))) q.src.splice(at, 0, root);
    return;
  }
  const cover = coveredBy(q, key);
  if (cover) q.src[q.src.indexOf(cover)] = key;
  else { const last = q.src.reduce((i, k, j) => (g.has(k) ? j : i), -1); q.src.splice(last + 1, 0, key); }
  q.src = q.src.filter((k) => !below.has(k)); // now covered by key
}
const OPEN_PARTS = new WeakMap(); // q → roots whose Parts fold the user opened
const LIST_MODE_LABELS = { joined: "one field for all entries", "per-item": "the form repeats it per entry" };
function fieldLabel(key, fk) { const f = itemFields(key).find((x) => x.key === fk); return f ? (f.label || f.key) : fk; }
function fieldsSummary(q, key) {
  if (!itemFields(key).length) return "";
  const c = chosenFields(q, key); const l = listQ(q, key) || {};
  return `${key}: ${c ? c.map((fk) => fieldLabel(key, fk)).join(", ") || "no entry questions" : "not decided"}${l.mode === "per-item" ? " · per entry" : ""}${l.max ? ` (max ${l.max})` : ""}`;
}
// the like chain of an item: [like question, its prefill] as far as it resolves
function likeChain(k) {
  const x = mainByKey(k); const like = x && x.like ? mainByKey(x.like) : null;
  return { like, prefill: like?.prefill || "" };
}
function chainHtml(k) {
  const x = mainByKey(k); if (!x?.like) return `<span class="small muted">no like</span>`;
  const { like, prefill } = likeChain(k);
  if (!like) return `<span class="badge danger" title="like names no MAIN question">like ${esc(x.like)}?</span>`;
  const typeDiff = like.input_type !== x.input_type ? ` <span class="badge warning" title="${esc(`${x.input_type} entry question, ${like.input_type} like question`)}">type differs</span>` : "";
  return `<span class="small">≈ <a href="#/main/${encodeURIComponent(like.key)}">${esc(like.key)}</a> ${prefill ? `← <code>${esc(prefill)}</code>${like.prefill_suggested ? " ?" : ""}` : `<span class="warn-text" title="for a linked person this entry question can't be filled">no prefill</span>`}</span>${typeDiff}`;
}

function noteClass(note) { return /^CHECK/.test(note || "") ? "err-text" : /^SUGGESTED/.test(note || "") ? "warn-text" : ""; }

function usage() {
  const u = new Map(mains().map((m) => [m.key, []]));
  for (const p of shownPlatforms()) for (const q of p.questions) {
    if (q.resolution !== "mapped") continue;
    const add = (k, via) => {
      if (!u.has(k)) u.set(k, []);
      if (!u.get(k).some((x) => x.q === q)) u.get(k).push(via ? { p, q, via } : { p, q });
    };
    for (const s of q.src) add(s);
    // a MAIN question picked as an attribute per item (its `like`) counts as used, via the list question
    for (const s of q.src) for (const fk of chosenFields(q, s) || []) {
      const f = itemFields(s).find((x) => x.key === fk);
      if (f?.like) add(f.like, s);
    }
  }
  return u;
}
function opUsage() {
  const u = new Map();
  for (const p of shownPlatforms()) for (const q of p.questions)
    if (q.resolution === "mapped" && q.operation) u.set(q.operation, (u.get(q.operation) || 0) + 1);
  return u;
}
// What an "on the platform" question still lacks for its handover (idat explains it, the researcher answers it on
// the platform's form): its items, and for an item that cites documents the clauses it agrees to.
function handoverGaps(q) {
  const items = q.consents || [];
  if (!items.length) return ["no items"];
  const n = items.filter((c) => (c.docs || []).length && !(c.passages || []).length).length;
  return n ? [`${n} item${n > 1 ? "s" : ""} without clauses`] : [];
}
// Mapping progress counts the questions idat handles (done/total); "on the platform" questions are the handover,
// counted apart: complete = nothing missing (handoverGaps) and reviewed.
function progress(p) {
  const c = { mapped: 0, "platform-specific": 0, "not-needed": 0, open: 0, "on-platform": 0, done: 0, total: 0, all: p.questions.length,
    hand: { total: 0, ready: 0, reviewed: 0, complete: 0 } };
  for (const q of p.questions) {
    c[q.resolution]++;
    if (q.resolution === "on-platform") {
      const ready = !handoverGaps(q).length; const reviewed = q.review === "done";
      c.hand.total++; c.hand.ready += ready; c.hand.reviewed += reviewed; c.hand.complete += ready && reviewed;
    // "not needed" is a decision that needs no review tick: it counts as done
    } else { c.total++; if (q.review === "done" || q.resolution === "not-needed") c.done++; }
  }
  return c;
}
const handoverTitle = (h) => `handover of ${h.total} question${h.total > 1 ? "s" : ""} answered on the platform: ${h.complete} complete (items and clauses filled in, reviewed); ${h.total - h.ready} missing items or clauses, ${h.total - h.reviewed} not reviewed`;
function newOrda() { return { term: null, match: "none", path: "", workbook: "", proposed: "", suggested: false }; }

/* ---------- legal documents and what a question asks people to agree to ---------- */
const legalDocs = () => (S.data.legal_documents ||= []);
const docById = (id) => legalDocs().find((d) => d.id === id);
const CONSENT_LABELS = { declaration: "declares", agreement: "agrees to", acknowledgement: "acknowledges", consent: "consents to",
  commitment: "commits to", certification: "certifies", marketing: "marketing opt-in" };
const DOC_STATUS_TONE = { found: "success", unconfirmed: "warning", "not-found": "danger" };
// questions whose consent items refer to a document: [{p, q}]
function docUsage() {
  const u = new Map(legalDocs().map((d) => [d.id, []]));
  for (const p of platforms()) for (const q of p.questions) for (const c of q.consents || []) for (const id of c.docs || []) {
    if (!u.has(id)) u.set(id, []);
    if (!u.get(id).some((x) => x.q === q)) u.get(id).push({ p, q });
  }
  return u;
}
// European Commission enforcement documents (tools/ec_documents.py): read-only here, cited by help tips/cards ("doc").
const ecDocs = () => S.data.ec_documents || [];
const anyDoc = (id) => docById(id) || ecDocs().find((d) => d.id === id);
function docLink(id) {
  const d = docById(id);
  if (!d) return `<span class="chip unknown">${esc(id)}</span>`;
  const label = `<span class="badge ${DOC_STATUS_TONE[d.status] || ""}" title="${esc(d.status)}">${esc(d.kind)}</span> ${esc(d.title || d.id)}`;
  return d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener" title="${esc(d.note || d.url)}">${label} ↗</a>` : `<span title="${esc(d.note || "no URL")}">${label}</span>`;
}
const passageByRef = (r) => { const [d, p] = String(r).split("#"); return (docById(d)?.passages || []).find((x) => x.id === p); };
const passageHref = (r) => { const [d, p] = String(r).split("#"); return `#/legal/${encodeURIComponent(d)}?p=${encodeURIComponent(p || "")}`; };
// The "Agrees to" rows of a platform question: one per thing it asks people to declare, accept or consent to.
function consentRows(q, ref) {
  if (q.category !== "legal" && !(q.consents || []).length) return "";
  const items = (q.consents || []).map((c, i) => {
    const co = reg(c);
    return `<div class="consent">
      <select data-o="${co}" data-f="kind" aria-label="Kind">${S.enums.consent_kinds.map((k) => `<option value="${k}" ${c.kind === k ? "selected" : ""}>${esc(CONSENT_LABELS[k] || k)}</option>`).join("")}</select>
      <input class="grow" style="flex:1" data-o="${co}" data-f="text" value="${esc(c.text)}" aria-label="What is agreed to" placeholder="what the person declares, accepts or consents to">
      <label class="check"><input type="checkbox" data-o="${co}" data-f="optional" ${c.optional ? "checked" : ""}> optional</label>
      <button type="button" class="btn btn-small btn-ghost" data-a="consent-del" data-i="${i}" ${ref} aria-label="Remove item">×</button>
      <div class="chips consent-docs">${(c.docs || []).map((id, j) => `<span class="chip">${docLink(id)}
          <button type="button" aria-label="Remove ${esc(id)}" data-a="consent-doc-del" data-c="${i}" data-i="${j}" ${ref}>×</button></span>`).join("")}
        <input list="legal-doc-ids" size="16" placeholder="+ document…" data-a-input="consent-doc-add" data-c="${i}" ${ref} aria-label="Add a legal document"></div>
      ${(c.docs || []).length || (c.passages || []).length ? `<div class="chips consent-docs"><span class="small muted">clauses:</span>${(c.passages || []).map((r, j) => `<span class="chip" title="${esc(passageByRef(r)?.quote || "unknown passage")}"><a href="${passageHref(r)}">${esc(passageByRef(r)?.label || r)}</a>
          <button type="button" aria-label="Remove ${esc(r)}" data-a="consent-pass-del" data-c="${i}" data-i="${j}" ${ref}>×</button></span>`).join("")}
        <select data-a-input="consent-pass-add" data-c="${i}" ${ref} aria-label="Add a clause this item agrees to"><option value="">+ clause…</option>${(c.docs || []).flatMap((id) => (docById(id)?.passages || []).map((ps) => `<option value="${esc(`${id}#${ps.id}`)}">${esc(id)}: ${esc(ps.label || ps.quote.slice(0, 60))}</option>`)).join("")}</select></div>` : ""}</div>`;
  }).join("");
  return `<div class="edit-row"><span class="lbl">Agrees to</span><div class="consents">${items || `<span class="small warn-text">nothing recorded yet</span>`}
    <div><button type="button" class="btn btn-small" data-a="consent-add" ${ref}>+ item</button></div></div></div>`;
}

/* ---------- ORDA paths ---------- */
const EXTERNAL_PREFIXES = ["dpv"]; // imported by ORDA, not in the snapshot
function ordaTerm(id) { return S.ordaByIri.get(id) || null; }
function parsePath(path) {
  return (path || "").split("/").map((x) => x.trim()).filter(Boolean)
    .map((x) => ({ curie: x.replace(/^\^/, "").trim(), inverse: x.startsWith("^") }));
}
function stepProblem(step) {
  const t = ordaTerm(step.curie);
  if (t) return t.deprecated ? "deprecated" : (t.kind.endsWith("property") ? "" : "not a property");
  return EXTERNAL_PREFIXES.includes(step.curie.split(":")[0]) ? "" : "unknown";
}
function pathProblems(path) { return parsePath(path).filter((st) => stepProblem(st)).map((st) => `${st.curie}: ${stepProblem(st)}`); }
function termInfoHtml(t) {
  return `<div class="small"><strong>${esc(t.curie)}</strong> <span class="badge">${esc(t.kind)}</span> ${esc(t.label)}
    ${t.deprecated ? `<span class="badge danger">deprecated</span>` : ""}${t.proposed ? `<span class="badge warning" title="proposed for ORDA 1.1.0, not agreed yet">proposed</span>` : ""}<br>
    ${t.definition ? `<span class="muted">${esc(t.definition)}</span><br>` : ""}
    ${t.domain.length ? `domain: <code>${esc(t.domain.join(", "))}</code> ` : ""}${t.range.length ? `range: <code>${esc(t.range.join(", "))}</code>` : ""}</div>`;
}
function pathStepsHtml(path) {
  const steps = parsePath(path);
  if (!steps.length) return "";
  return `<ol class="small" style="margin:0;padding-left:20px">${steps.map((st) => {
    const t = ordaTerm(st.curie); const problem = stepProblem(st);
    return `<li>${st.inverse ? `<span class="badge info" title="walked backwards">inverse</span> ` : ""}<code>${esc(st.curie)}</code>
      ${t && t.proposed ? `<span class="badge warning" title="proposed for ORDA 1.1.0, not agreed yet">proposed</span> ` : ""}${t ? `<span class="muted">${esc(t.label)} · ${esc((st.inverse ? t.range : t.domain).join(", ") || "?")} → ${esc((st.inverse ? t.domain : t.range).join(", ") || "?")}</span>` : ""}
      ${problem ? `<span class="${problem === "unknown" || problem === "deprecated" ? "err-text" : "warn-text"}">${esc(problem)}</span>` : ""}
      ${!t && !problem ? `<span class="muted">imported vocabulary</span>` : ""}</li>`;
  }).join("")}</ol>`;
}
function slugify(t) {
  return t.toLowerCase().normalize("NFKD").replace(/[^\w\s-]/g, "").trim().split(/\s+/).slice(0, 4).join("-").replace(/_/g, "-");
}

/* ---------- icons (idat's allowlisted icons, served by serve.py from icons.json) ---------- */
const icon = (name, cls = "") => (name ? `<span class="icon ${cls}" style="--icon:url('/api/icon/${encodeURIComponent(name)}')" aria-hidden="true"></span>` : "");

/* ---------- help content: helper line, help-panel tips, cards (IDAT-help-cards-proposal.md) ---------- */
const TONE_LABELS = { requirement: "Requirement", pitfall: "Common pitfall", tip: "Tip", community: "Community insight" };
const TONE_EYEBROW = { requirement: "What's required", pitfall: "Common pitfall", tip: "Tip", community: "Community insight" };
// idat's default icons of the tones these kinds are exported as (<c-help.insight-card>: neutral, insight, info)
const TONE_ICON = { requirement: "info", pitfall: "target", tip: "info", community: "info" };
const toneRank = (t) => Math.max(0, (S.enums.card_tones || Object.keys(TONE_LABELS)).indexOf(t));
const isSuggested = (x) => x && x.suggested === true;
// re-rendered after every edit, so a preview follows the text being typed
S.previews = new Map();
function refreshPreviews() { for (const [id, fn] of S.previews) { const el = document.getElementById(id); if (el) el.innerHTML = fn(); } }

// Help markup, as idat's |help_markup filter renders it (idat/core/templatetags/idat_base_tags.py):
// **bold**, *italic*, [text](https://…), "- " list items, a blank line between paragraphs. Escaped first.
function helpInline(line) {
  return esc(line)
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, "<strong>$1</strong>")
    .replace(/(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])/g, "<em>$1</em>");
}
function helpMarkup(text) {
  const out = [];
  for (const chunk of String(text ?? "").replace(/\r\n/g, "\n").trim().split(/\n\s*\n/)) {
    let para = []; let items = [];
    const flushP = () => { if (para.length) out.push(`<p>${para.join("<br>")}</p>`); para = []; };
    const flushL = () => { if (items.length) out.push(`<ul>${items.join("")}</ul>`); items = []; };
    for (const line of chunk.split("\n").filter((l) => l.trim())) {
      if (/^\s*[-•]\s+/.test(line)) { flushP(); items.push(`<li>${helpInline(line.replace(/^\s*[-•]\s+/, ""))}</li>`); }
      else { flushL(); para.push(helpInline(line.trim())); }
    }
    flushP(); flushL();
  }
  return out.join("");
}
// B / I / link above a help text; Ctrl+B and Ctrl+I work in the textarea too
function mdToolbar(xo) {
  return `<div class="md-bar" role="toolbar" aria-label="Formatting">
    <button type="button" class="btn btn-small btn-ghost" data-a="md" data-md="bold" data-for="${xo}" title="Bold (Ctrl+B)" aria-label="Bold"><b>B</b></button>
    <button type="button" class="btn btn-small btn-ghost" data-a="md" data-md="italic" data-for="${xo}" title="Italic (Ctrl+I)" aria-label="Italic"><i>I</i></button>
    <button type="button" class="btn btn-small btn-ghost" data-a="md" data-md="link" data-for="${xo}" title="Link" aria-label="Link">link</button>
    <button type="button" class="btn btn-small btn-ghost" data-a="md" data-md="list" data-for="${xo}" title="Bullet list" aria-label="Bullet list">• list</button>
    <span class="small muted">**bold** · *italic* · [text](https://…) · "- " list · blank line = new paragraph</span></div>`;
}
function applyMd(ta, kind) {
  const { selectionStart: a, selectionEnd: b, value: v } = ta;
  const sel = v.slice(a, b);
  let ins, from, to;
  if (kind === "bold" || kind === "italic") {
    const m = kind === "bold" ? "**" : "*"; const t = sel || (kind === "bold" ? "bold text" : "italic text");
    ins = m + t + m; from = a + m.length; to = from + t.length;
  } else if (kind === "link") {
    const url = prompt("Link URL (https://…)", /^https?:\/\//.test(sel) ? sel : "https://");
    if (!url) return;
    const t = sel && !/^https?:\/\//.test(sel) ? sel : "link text";
    ins = `[${t}](${url.trim()})`; from = a + 1; to = from + t.length;
  } else {
    const start = v.lastIndexOf("\n", a - 1) + 1;
    const block = v.slice(start, b) || "item";
    ins = block.split("\n").map((l) => (/^\s*[-•]\s+/.test(l) ? l : `- ${l}`)).join("\n");
    ta.setSelectionRange(start, b); from = start; to = start + ins.length;
  }
  ta.focus();
  ta.setRangeText(ins, ta.selectionStart, ta.selectionEnd, "end");
  ta.setSelectionRange(from, to);
  ta.dispatchEvent(new Event("input", { bubbles: true }));
}

function insufficientCard(c) { return c.tone === "community" && (c.data === "insufficient" || (Number.isInteger(c.sample) && c.sample < 10)); }
function cardHtml(c) {
  const low = insufficientCard(c);
  const plat = c.platform ? platformBySlug(c.platform) : null;
  const footer = c.footer || (Number.isInteger(c.sample) && !low ? `n = ${c.sample} · pattern, not a rule` : "");
  return `<div class="hcard hcard-${low ? "insufficient" : c.tone}">${icon(TONE_ICON[c.tone] || "lightbulb", "hcard-icon")}
    <div class="hcard-text"><div class="hcard-eyebrow">${esc(c.eyebrow || (low ? "Not enough data yet" : TONE_EYEBROW[c.tone]))}${c.from_limits ? ` <span class="badge" title="drafted from ${esc(c.from_limits)}'s form limits">form limit</span>` : ""}${isSuggested(c) ? ` <span class="badge warning">suggestion</span>` : ""}</div>
      <div class="help-text">${low ? "<p>Fewer than 10 comparable applications so far. We show community numbers once enough researchers share anonymised data.</p>" : helpMarkup(c.body)}</div>
      ${footer ? `<div class="small muted">${esc(footer)}</div>` : ""}</div>
    ${plat ? `<span class="hcard-logo" title="${esc(plat.name)} only">${esc(plat.name.charAt(0))}</span>` : ""}</div>`;
}
// The help panel as idat shows it: cards in tone order, at most 3, then "+ n more tips"; the tips as accordion.
function helpPreviewHtml(obj, derived = []) {
  const all = [...(obj.cards || []), ...derived].map((c, i) => ({ c, i }))
    .sort((a, b) => toneRank(a.c.tone) - toneRank(b.c.tone) || a.i - b.i).map((x) => x.c);
  const shown = all.slice(0, 3); const more = all.length - shown.length;
  const tips = (obj.tips || []).map((t) => `<details class="htip"><summary>${esc(t.title || "(no title)")}</summary><div class="small htip-body"><div class="help-text">${helpMarkup(t.body)}</div>${t.source ? `<div class="muted">${t.url ? `<a href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.source)} ↗</a>` : esc(t.source)}</div>` : ""}</div></details>`).join("");
  return `${obj.help ? `<div class="small"><span class="muted">Under the field:</span> ${esc(obj.help)}</div>` : ""}
    ${shown.map(cardHtml).join("")}${more ? `<div class="small" style="color:var(--text-link)">+ ${more} more tip${more > 1 ? "s" : ""}</div>` : ""}
    ${tips ? `<div class="htips">${tips}</div>` : ""}
    ${!all.length && !tips && !obj.help ? `<span class="small muted">No help yet.</span>` : ""}`;
}
function helpEditorHtml(obj) {
  obj.tips ||= []; obj.cards ||= [];
  const o = reg(obj);
  const move = (list, i, n) => `${i > 0 ? `<button type="button" class="btn btn-small btn-ghost" data-a="help-move" data-list="${list}" data-i="${i}" data-dir="-1" data-o="${o}" aria-label="Move up">↑</button>` : ""}${i < n - 1 ? `<button type="button" class="btn btn-small btn-ghost" data-a="help-move" data-list="${list}" data-i="${i}" data-dir="1" data-o="${o}" aria-label="Move down">↓</button>` : ""}`;
  const head = (list, i, x, label) => `${isSuggested(x) ? `<span class="badge warning">suggestion</span><button type="button" class="btn btn-small" data-a="help-accept" data-o="${reg(x)}">Accept</button>
      <button type="button" class="btn btn-small" data-a="help-del" data-list="${list}" data-i="${i}" data-o="${o}">Reject</button>` : ""}
    ${move(list, i, obj[list].length)}${isSuggested(x) ? "" : `<button type="button" class="btn btn-small btn-ghost" data-a="help-del" data-list="${list}" data-i="${i}" data-o="${o}" aria-label="Remove ${label}">×</button>`}`;
  const docField = (xo, x) => `<input class="mono" list="doc-ids" data-o="${xo}" data-f="doc" value="${esc(x.doc || "")}" placeholder="document id (optional)" size="26" aria-label="Cited document"
      title="${esc(x.doc ? (anyDoc(x.doc)?.title || "unknown document") : "A legal or Commission document this cites: its URL is used when the URL field is empty")}">
    <input class="mono" list="passage-ids" data-o="${xo}" data-f="passage" value="${esc(x.passage || "")}" placeholder="passage: doc#id (optional)" size="26" aria-label="Cited passage"
      title="A highlighted clause this rests on (Legal → document → Text): exported with its quote and a link to it">`;
  const src = (xo, x) => `<div class="edit-row small"><input data-o="${xo}" data-f="source" value="${esc(x.source || "")}" placeholder="source, e.g. DSA 40 Collaboratory FAQ" size="30" aria-label="Source">
    <input class="mono grow" style="flex:1" data-o="${xo}" data-f="url" value="${esc(x.url || "")}" placeholder="https://…" aria-label="Source URL">${docField(xo, x)}</div>`;
  const tips = obj.tips.map((t, i) => { const to = reg(t); return `<div class="help-item ${isSuggested(t) ? "suggested" : ""}">
    <div class="edit-row"><input class="grow" style="flex:1;font-weight:600" data-o="${to}" data-f="title" value="${esc(t.title)}" placeholder="question, e.g. How detailed should my research question be?" aria-label="Tip title">${head("tips", i, t, "tip")}</div>
    ${mdToolbar(to)}<textarea rows="3" data-o="${to}" data-f="body" data-md-target="${to}" aria-label="Tip text" placeholder="answer">${esc(t.body)}</textarea>${src(to, t)}</div>`; }).join("");
  const cards = obj.cards.map((c, i) => { const co = reg(c); return `<div class="help-item ${isSuggested(c) ? "suggested" : ""}">
    <div class="edit-row"><select data-o="${co}" data-f="tone" data-rerender="view" aria-label="Tone">${Object.keys(TONE_LABELS).map((t) => `<option value="${t}" ${c.tone === t ? "selected" : ""}>${esc(TONE_LABELS[t])}</option>`).join("")}</select>
      <select data-o="${co}" data-f="platform" aria-label="Scope"><option value="">every platform</option>${platforms12().map((p) => `<option value="${esc(p.slug)}" ${c.platform === p.slug ? "selected" : ""}>${esc(p.name)} only</option>`).join("")}</select>
      <input data-o="${co}" data-f="eyebrow" value="${esc(c.eyebrow || "")}" placeholder="${esc(TONE_EYEBROW[c.tone] || "eyebrow")}" size="18" aria-label="Eyebrow (optional)">
      ${c.tone === "community" ? `<input type="number" min="0" style="width:70px" data-o="${co}" data-f="sample" data-t="int" value="${esc(c.sample ?? "")}" placeholder="n" aria-label="Sample size">` : ""}
      <span class="grow" style="flex:1"></span>${head("cards", i, c, "card")}</div>
    ${mdToolbar(co)}<textarea rows="2" data-o="${co}" data-f="body" data-md-target="${co}" aria-label="Card text" placeholder="one piece of static advice, one or two sentences">${esc(c.body)}</textarea>
    <div class="edit-row small"><input class="grow" style="flex:1" data-o="${co}" data-f="footer" value="${esc(c.footer || "")}" placeholder="footer: Source: Art. 40(8)(c) DSA · or · n = 11 · pattern, not a rule · curated Nov 2026" aria-label="Footer">
      <input class="mono" data-o="${co}" data-f="url" value="${esc(c.url || "")}" placeholder="https://…" size="30" aria-label="Source URL">${docField(co, c)}</div></div>`; }).join("");
  return `<h3>Tips <span class="small muted">accordion in the help panel: a question and its answer</span></h3>${tips || `<span class="small muted">none</span>`}
    <div><button type="button" class="btn btn-small" data-a="help-add" data-list="tips" data-o="${o}">+ tip</button></div>
    <h3>Cards <span class="small muted">Requirement → Common pitfall → Tip → Community insight; platform scope shows the logo only, so name the platform in the text</span></h3>${cards || `<span class="small muted">none</span>`}
    <div><button type="button" class="btn btn-small" data-a="help-add" data-list="cards" data-o="${o}">+ card</button></div>`;
}
function helpSectionBody(obj, derived = () => []) {
  const id = `help-preview-${S.previews.size}`;
  S.previews.set(id, () => helpPreviewHtml(obj, derived()));
  return `<div class="help-grid"><div class="edit">${helpEditorHtml(obj)}</div>
    <div><div class="small muted">Preview (help panel)</div><div class="help-panel" id="${id}">${helpPreviewHtml(obj, derived())}</div></div></div>`;
}

/* ---------- validation rules: platform "constraints" (form limits) and MAIN "validation" (IDAT's rule) ---------- */
const RULE_LABELS = { min_chars: "min characters", max_chars: "max characters", min_words: "min words", max_words: "max words",
  max_mb: "max MB per file", max_files: "max files", max_months: "max months", min_items: "min items", max_items: "max items" };
const typeClass = (t) => (t === "file_upload" ? "file" : t === "date_select" ? "date" : ["selection", "multi_select", "iso-3166-1"].includes(t) ? "choice" : "text");
const RULES_BY_CLASS = { text: ["min_chars", "max_chars", "min_words", "max_words"], file: ["max_mb", "max_files"], date: ["max_months"], choice: ["min_items", "max_items"] };
const hasRules = (c) => !!c && Object.keys(c).some((k) => k !== "note");
function limitParts(c) {
  if (!c) return [];
  const n = (v) => Number(v).toLocaleString("en");
  return [
    c.min_chars != null && `≥ ${n(c.min_chars)} chars`, c.max_chars != null && `≤ ${n(c.max_chars)} chars`,
    c.min_words != null && `≥ ${n(c.min_words)} words`, c.max_words != null && `≤ ${n(c.max_words)} words`,
    c.format && c.format, (c.file_types || []).length && c.file_types.join(", "),
    c.max_mb != null && `≤ ${c.max_mb} MB`, c.max_files != null && `≤ ${c.max_files} file${c.max_files === 1 ? "" : "s"}`,
    c.max_months != null && `≤ ${c.max_months} months`, c.min_items != null && `≥ ${c.min_items} items`, c.max_items != null && `≤ ${c.max_items} items`,
  ].filter(Boolean);
}
const limitChips = (c) => limitParts(c).map((x) => `<span class="badge info">${esc(x)}</span>`).join(" ");
// number inputs for the rules that fit the input type; data-field is "constraints" or "validation"
function rulesEditorHtml(owner, field, type, ref) {
  const c = owner[field] || {}; const cls = typeClass(type);
  const keys = [...new Set([...RULES_BY_CLASS[cls], ...Object.keys(c).filter((k) => k in RULE_LABELS)])];
  return `<span class="rules">${keys.map((k) => `<label class="small">${esc(RULE_LABELS[k])}<input type="number" min="0" style="width:84px" value="${esc(c[k] ?? "")}" data-a-input="rule" data-field="${field}" data-rule="${k}" ${ref}></label>`).join("")}
    ${cls === "text" ? `<label class="small">format<select data-a-input="rule" data-field="${field}" data-rule="format" ${ref}>${(S.enums.constraint_formats || [""]).map((f) => `<option value="${f}" ${(c.format || "") === f ? "selected" : ""}>${f || "any"}</option>`).join("")}</select></label>` : ""}
    ${cls === "file" ? `<label class="small">file types<input size="22" value="${esc((c.file_types || []).join(", "))}" placeholder="pdf, png" data-a-input="rule" data-field="${field}" data-rule="file_types" ${ref}></label>` : ""}</span>`;
}
// platform questions mapped to MAIN question m that carry form limits (Art. 40(12) only)
function linkedLimits(m) {
  const out = [];
  for (const p of platforms12()) for (const q of p.questions)
    if (q.resolution === "mapped" && q.src.includes(m.key) && hasRules(q.constraints)) out.push({ p, q, c: q.constraints, shared: q.src.length > 1 });
  return out;
}
// The strictest limits one answer must meet. A limit on a question composed from several MAIN answers
// (shared) caps each part, so it counts for maxima only.
function strictest(m) {
  const own = m.validation || {}; const L = linkedLimits(m);
  const pick = (rule, better, onlyOwn) => {
    const cands = [...(own[rule] != null ? [{ v: own[rule], who: "IDAT" }] : []),
      ...L.filter((x) => x.c[rule] != null && (!onlyOwn || !x.shared)).map((x) => ({ v: x.c[rule], who: `${x.p.name} ${x.q.key}` }))];
    return cands.sort((a, b) => (better === "min" ? a.v - b.v : b.v - a.v))[0] || null;
  };
  return { max_chars: pick("max_chars", "min"), min_chars: pick("min_chars", "max", true), max_words: pick("max_words", "min"),
    min_words: pick("min_words", "max", true), max_mb: pick("max_mb", "min"), max_files: pick("max_files", "min") };
}
// limits no single answer can meet: the MAIN question is too coarse for these platforms
function limitConflicts(m) {
  const s = strictest(m); const out = [];
  const clash = (lo, hi, unit) => { if (s[lo] && s[hi] && s[lo].v > s[hi].v) out.push(`${s[lo].who} needs at least ${s[lo].v} ${unit}, ${s[hi].who} allows at most ${s[hi].v}`); };
  clash("min_chars", "max_chars", "characters"); clash("min_words", "max_words", "words");
  const typed = linkedLimits(m).filter((x) => (x.c.file_types || []).length);
  if (typed.length > 1) {
    const common = typed.map((x) => new Set(x.c.file_types)).reduce((a, b) => new Set([...a].filter((t) => b.has(t))));
    if (!common.size) out.push(`no file type is accepted by all of ${typed.map((x) => `${x.p.name} ${x.q.key}`).join(", ")}`);
  }
  return out;
}
// Platform-scoped tip cards drafted from the platforms' form limits. They are stored on the MAIN question as
// suggestions ("from_limits": "<slug>:<question key>") to accept or remove like any other card; a removed one
// is remembered in "limit_cards_rejected" and not offered again. A question composed from several MAIN answers
// gets its maxima only, as a limit for the combined answer.
function limitCardState(m) {
  const have = new Map((m.cards || []).filter((c) => c.from_limits).map((c) => [c.from_limits, c]));
  const rejected = new Set(m.limit_cards_rejected || []);
  const all = derivedCards(m);
  return {
    fresh: all.filter((d) => !have.has(d.from_limits) && !rejected.has(d.from_limits)),
    stale: all.filter((d) => have.has(d.from_limits) && (have.get(d.from_limits).body !== d.body || have.get(d.from_limits).footer !== d.footer)),
    gone: [...have.keys()].filter((k) => !all.some((d) => d.from_limits === k)),
    rejected: [...rejected],
  };
}
function limitCardsRow(m) {
  const s = limitCardState(m); const o = reg(m);
  if (!s.fresh.length && !s.stale.length && !s.gone.length && !s.rejected.length) return "";
  return `<div class="edit-row small"><span class="muted">Cards from the platforms' form limits:</span>
    ${s.fresh.length ? `<button type="button" class="btn btn-small" data-a="limit-cards-add" data-o="${o}">Suggest ${s.fresh.length} card${s.fresh.length > 1 ? "s" : ""}</button>` : ""}
    ${s.stale.length ? `<span class="warn-text">${s.stale.length} out of date (the limits changed)</span><button type="button" class="btn btn-small" data-a="limit-cards-update" data-o="${o}">Update as suggestion</button>` : ""}
    ${s.gone.length ? `<span class="warn-text">${s.gone.length} for a limit that no longer exists</span>` : ""}
    ${s.rejected.length ? `<span class="muted">${s.rejected.length} removed</span><button type="button" class="btn btn-small btn-ghost" data-a="limit-cards-unreject" data-o="${o}">Offer again</button>` : ""}</div>`;
}
function derivedCards(m) {
  const words = (c) => limitParts(c).join(", ").replace(/≤/g, "at most").replace(/≥/g, "at least").replace(/ chars\b/g, " characters");
  return linkedLimits(m).map(({ p, q, c, shared }) => {
    const cc = shared ? Object.fromEntries(Object.entries(c).filter(([k]) => k.startsWith("max_"))) : c;
    if (!limitParts(cc).length) return null;
    const others = q.src.filter((k) => k !== m.key).map((k) => mainByKey(k)?.text || k).join(", ");
    return { tone: "tip", platform: p.slug, eyebrow: "", footer: `Source: ${p.name} application form (${q.key})`, url: "",
      suggested: true, from_limits: `${p.slug}:${q.key}`,
      body: shared ? `${p.name} asks for this together with ${others} in one field: ${words(cc)} for all of it.` : `${p.name} accepts ${words(cc)} here.` };
  }).filter(Boolean);
}
function liveRow(q, ref) {
  if (!q.live_key) return "";
  return `<div class="edit-row"><span class="lbl" title="the field formwatch captured on the live form (tools/formwatch_sync.py)">Live form</span>
    <code class="small">${esc(q.live_key)}</code>
    ${q.live_key_suggested ? `<span class="badge warning" title="matched by similar text">suggested</span><button type="button" class="btn btn-small" data-a="live-accept" ${ref}>Accept</button>` : ""}
    <button type="button" class="btn btn-small" data-a="live-unlink" ${ref} title="not this field: remove the link">Unlink</button></div>`;
}
function limitsRow(q, ref) {
  const c = q.constraints;
  const relevant = hasRules(c) || ["text", "file"].includes(typeClass(q.input_type));
  if (!relevant) return "";
  return `<div class="edit-row"><span class="lbl" title="limits the platform's form enforces">Limits</span>
    ${hasRules(c) ? limitChips(c) : `<span class="small muted">none recorded</span>`}
    ${q.constraints_suggested ? `<span class="badge warning" title="parsed from the details/comments text">suggested</span><button type="button" class="btn btn-small" data-a="cons-accept" ${ref}>Accept</button>` : ""}
    <details class="rules-edit"><summary class="small">edit</summary>${rulesEditorHtml(q, "constraints", q.input_type, ref)}
      ${c?.note ? `<div class="small muted">from: “${esc(c.note)}”</div>` : ""}</details></div>`;
}

/* ---------- validation & issues ---------- */
function validate() {
  const errs = [];
  const keys = new Set(); const opKeys = new Set(ops().map((o) => o.key));
  for (const m of mains()) {
    if (!m.key) errs.push({ text: "MAIN question without key", href: "#/main" });
    else if (keys.has(m.key)) errs.push({ text: `Duplicate MAIN key ${m.key}`, href: `#/main/${encodeURIComponent(m.key)}` });
    keys.add(m.key);
    if (m.parent && !mains().some((x) => x.key === m.parent)) errs.push({ text: `${m.key}: unknown broader question (parent) “${m.parent}”`, href: `#/main/${encodeURIComponent(m.key)}` });
    for (const k of listItems(m)) {
      const href = `#/main/${encodeURIComponent(m.key)}`;
      if (!mainByKey(k)) errs.push({ text: `${m.key}: entry question “${k}” is no MAIN question`, href });
      else if (isList(mainByKey(k)) || k === m.key) errs.push({ text: `${m.key}: entry question “${k}” is a list itself`, href });
      else if (listOf(k) !== m) errs.push({ text: `${k}: entry question of both ${listOf(k).key} and ${m.key}`, href });
    }
    if (isList(m) && !m.card) errs.push({ text: `${m.key}: a list needs a card (add an entry question)`, href: `#/main/${encodeURIComponent(m.key)}` });
    if (m.card && !isList(m)) errs.push({ text: `${m.key}: has a card but input type ${m.input_type}: set it to list`, href: `#/main/${encodeURIComponent(m.key)}` });
    for (const x of showWhenProblems(m)) errs.push({ text: `${m.key}: show only when: ${x}`, href: `#/main/${encodeURIComponent(m.key)}` });
  }
  const docIds = new Set();
  for (const d of legalDocs()) {
    if (!d.id || docIds.has(d.id)) errs.push({ text: `Legal document id missing or duplicated (“${d.id}”)`, href: "#/legal" });
    docIds.add(d.id);
  }
  const catKeys = new Set();
  const badRules = (r) => [["min_chars", "max_chars"], ["min_words", "max_words"], ["min_items", "max_items"]].filter(([lo, hi]) => r && r[lo] != null && r[hi] != null && r[lo] > r[hi]).map(([lo, hi]) => `${lo} > ${hi}`);
  for (const c of S.data.categories || []) {
    if (!/^[a-z][a-z0-9_]*$/.test(c.key || "")) errs.push({ text: `Group “${c.key}”: key must be lowercase letters, digits and underscores`, href: "#/categories" });
    if (catKeys.has(c.key)) errs.push({ text: `Group ${c.key}: listed twice`, href: "#/categories" });
    catKeys.add(c.key);
  }
  const stepKeys = new Set(); const placed = new Set();
  for (const st of flowSteps()) {
    if (!/^[a-z][a-z0-9_]*$/.test(st.key || "")) errs.push({ text: `Wizard section “${st.key}”: key must be lowercase letters, digits and underscores`, href: "#/flow" });
    if (stepKeys.has(st.key)) errs.push({ text: `Wizard section ${st.key}: listed twice`, href: "#/flow" });
    stepKeys.add(st.key);
    if (!(st.label || "").trim()) errs.push({ text: `Wizard section ${st.key}: label is empty`, href: "#/flow" });
    for (const x of st.cards || []) if (!TONE_LABELS[x.tone]) errs.push({ text: `Wizard section ${st.key}: help card with unknown tone “${x.tone}”`, href: "#/flow" });
    for (const pg of st.pages) for (const e of pg.questions) {
      if (!mainByKey(e.key)) errs.push({ text: `Wizard section ${st.key}: unknown MAIN question “${e.key}”`, href: "#/flow" });
      else if (placed.has(e.key)) errs.push({ text: `Wizard section ${st.key}: ${e.key} is on two pages`, href: "#/flow" });
      else if (listOf(e.key)) errs.push({ text: `Wizard section ${st.key}: ${e.key} is an entry question of ${listOf(e.key).key}, asked in its block: take it off the page`, href: "#/flow" });
      placed.add(e.key);
    }
  }
  for (const m of mains()) {
    const href = `#/main/${encodeURIComponent(m.key)}`;
    if (!catKeys.has(m.category)) errs.push({ text: `${m.key}: unknown group “${m.category}”`, href });
    for (const b of badRules(m.validation)) errs.push({ text: `${m.key}: validation ${b}`, href });
    for (const t of m.tips || []) if (!(t.title || "").trim()) errs.push({ text: `${m.key}: help tip without title`, href });
  }
  for (const p of platforms()) for (const q of p.questions) {
    const href = `#/platform/${p.slug}?q=${encodeURIComponent(q.key)}`;
    if (!catKeys.has(q.category)) errs.push({ text: `${p.name} ${q.key}: unknown group “${q.category}”`, href });
    if (q.origin === "editor" && !(q.text || "").trim()) errs.push({ text: `${p.name} ${q.key}: added question without text`, href });
    for (const b of badRules(q.constraints)) errs.push({ text: `${p.name} ${q.key}: limits ${b}`, href });
  }
  const labels = new Map();
  for (const c of S.data.categories || []) {
    const l = (c.label || "").trim().toLowerCase();
    if (!l) errs.push({ text: `Category ${c.key}: label is empty`, href: "#/categories" });
    else if (labels.has(l)) errs.push({ text: `Category ${c.key}: label “${c.label}” is also used by ${labels.get(l)}`, href: "#/categories" });
    else labels.set(l, c.key);
  }
  for (const p of platforms()) for (const q of p.questions) for (const c of q.consents || []) for (const id of c.docs || [])
    if (!docIds.has(id)) errs.push({ text: `${p.name} ${q.key}: consent refers to unknown legal document “${id}”`, href: `#/platform/${p.slug}?q=${encodeURIComponent(q.key)}` });
  for (const p of platforms()) {
    const qk = new Set(p.questions.map((q) => q.key));
    for (const q of p.questions) {
      const href = `#/platform/${p.slug}?q=${encodeURIComponent(q.key)}`;
      const where = `${p.name} ${q.key}`;
      // an operation may produce the answer without MAIN sources; otherwise optional questions may stay
      // unanswered: for them a missing source is a warning (Issues), not an error
      if (q.resolution === "mapped" && !q.src.length && !q.operation && q.required !== false) errs.push({ text: `${where}: mapped without MAIN source`, href });
      for (const s of q.src) if (!keys.has(s)) errs.push({ text: `${where}: unknown MAIN key “${s}”`, href });
      if (q.operation && !opKeys.has(q.operation)) errs.push({ text: `${where}: unknown operation “${q.operation}”`, href });
      for (const c of q.conditions) if (!qk.has(c.question_id)) errs.push({ text: `${where}: condition references unknown question “${c.question_id}”`, href });
      if (q.list) {
        const k = q.list.key;
        if (!q.src.includes(k)) errs.push({ text: `${where}: list ${k} is not a MAIN source`, href });
        else if (!isList(mainByKey(k))) errs.push({ text: `${where}: ${k} is no list`, href });
        else for (const fk of q.list.items || []) if (!itemFields(k).some((f) => f.key === fk)) errs.push({ text: `${where}: ${k} has no item “${fk}”`, href });
        if (q.list.min != null && q.list.max != null && q.list.min > q.list.max) errs.push({ text: `${where}: min entries above max`, href });
      }
    }
  }
  return errs;
}

function issues() {
  const g = {
    errors: { title: "Errors (block saving)", tone: "danger", items: validate() },
    open: { title: "Open platform questions (no decision yet)", tone: "danger", items: [] },
    mappedNoSrc: { title: "Optional questions mapped without MAIN source or operation (not exported)", tone: "warning", items: [] },
    multi: { title: "Several MAIN sources but no operation (not exported)", tone: "warning", items: [] },
    unimpl: { title: "Operation used but not implemented in idat (validation/operator.py)", tone: "warning", items: [] },
    vmap: { title: "Translations (map-options) or fixed values (set-value) missing: untranslated answers fail in idat", tone: "warning", items: [] },
    cond: { title: "Conditions that are free text only (not exported)", tone: "warning", items: [] },
    keys: { title: "MAIN keys that are not valid identifiers", tone: "warning", items: [] },
    unused: { title: "MAIN questions not used by any platform", tone: "info", items: [] },
    ordaBad: { title: "ORDA paths with unknown or deprecated steps", tone: "danger", items: [] },
    ordaSuggested: { title: "Suggested ORDA alignments to review", tone: "warning", items: [] },
    orda: { title: "MAIN questions without ORDA path or term (gaps)", tone: "info", items: [] },
    flagged: { title: "Flagged mappings (note starts with CHECK)", tone: "danger", items: [] },
    suggested: { title: "Suggested remaps, parents and checklist links to review", tone: "warning", items: [] },
    opArity: { title: "Number of MAIN sources does not fit the operation's inputs", tone: "warning", items: [] },
    opPlatform: { title: "Operation used on a platform it is not assigned to", tone: "warning", items: [] },
    fieldsOpen: { title: "Mapped to a list, but which entry questions it needs is not decided", tone: "warning", items: [] },
    fieldsSuggested: { title: "Suggested entry questions to review", tone: "warning", items: [] },
    itemsUnused: { title: "Entry questions no platform question needs", tone: "info", items: [] },
    listMax: { title: "A list allows more entries than a platform takes", tone: "warning", items: [] },
    likeBroken: { title: "Entry questions of a list with linked people that can't be filled from the linked person's account", tone: "info", items: [] },
    finer: { title: "Platform questions more detailed than their MAIN question (candidates for a finer MAIN question)", tone: "warning", items: [] },
    legalOpen: { title: "Legal questions without a record of what they ask people to agree to", tone: "warning", items: [] },
    consentMapped: { title: "Consent or agreement questions still answered from MAIN (consent belongs on the platform's form: resolution “On the platform”)", tone: "warning", items: [] },
    consentNoPassages: { title: "Items answered on the platform without the clauses they agree to (pick passages so idat can explain them)", tone: "info", items: [] },
    legalDocs: { title: "Legal documents not found or not confirmed", tone: "warning", items: [] },
    double: { title: "Mapped to a MAIN question and to one of its narrower questions (the narrower part is counted twice)", tone: "danger", items: [] },
    limitConflict: { title: "Platform limits no single answer can meet (the MAIN question is too coarse: consider a short and a long version)", tone: "danger", items: [] },
    multiSame: { title: "Several MAIN sources, but granularity “same level” (should be “broader (composed)”)", tone: "warning", items: [] },
    typeMismatch: { title: "Input type differs between platform question and its MAIN question (file / date / choice / text)", tone: "warning", items: [] },
    optsUncovered: { title: "Platform options that the MAIN question's options do not cover", tone: "warning", items: [] },
    optsFrom: { title: "Options taken from each platform: a platform question without options, or answers not per platform", tone: "danger", items: [] },
    consSuggested: { title: "Suggested limits to review (parsed from details/comments)", tone: "warning", items: [] },
    helpSuggested: { title: "Suggested help texts to review", tone: "warning", items: [] },
    catMismatch: { title: "Platform question in another group than its MAIN question", tone: "info", items: [] },
    noHelp: { title: "MAIN questions used by several platforms without any help (helper line, tip or card)", tone: "info", items: [] },
    emptyGroups: { title: "Groups without questions", tone: "info", items: [] },
    notInFlow: { title: "MAIN questions not in the wizard flow (idat does not ask them)", tone: "warning", items: [] },
    pageTitles: { title: "Wizard sections with several pages, not all titled (the titles are the sidebar entries, breadcrumb and Back button)", tone: "warning", items: [] },
    emptySteps: { title: "Wizard sections without questions", tone: "info", items: [] },
    fillGap: { title: "Platform questions that get nothing when idat does not ask their MAIN question: their platform does not ask a question of its “show only when” rule (idat adds it). Set “When not asked, send” on the MAIN question or the platform question", tone: "warning", items: [] },
    swSuggested: { title: "Suggested “show only when” rules to review", tone: "warning", items: [] },
    otherMissing: { title: "Choice questions with an “Other” option that opens no text field", tone: "warning", items: [] },
    live: { title: `Live form differs (formwatch${S.live ? `, checked ${S.live.generated.slice(0, 10)}` : ""}; details in mappings/live/<platform>.md)`, tone: "warning", items: [] },
    liveSuggested: { title: "Suggested links to live form fields to review (formwatch)", tone: "warning", items: [] },
    liveLegal: { title: `Legal documents linked from the forms (fetch_legal.py --formwatch${S.live?.legal ? `, ${S.live.legal.generated.slice(0, 10)}` : ""}; details in mappings/live/legal.md)`, tone: "warning", items: [] },
    legalChanged: { title: "Legal documents with a new version since they were reviewed (open the document: Changes, then Mark as reviewed)", tone: "warning", items: [] },
  };
  const norm = (x) => String(x || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  for (const d of legalDocs()) if (d.status !== "found" || !d.url) g.legalDocs.items.push({ text: `${d.title || d.id} (${d.status}${d.url ? "" : ", no URL"})${d.note ? ` — ${d.note}` : ""}`, href: "#/legal" });
  for (const p of shownPlatforms()) for (const q of p.questions) {
    const href = `#/platform/${p.slug}?q=${encodeURIComponent(q.key)}`;
    const label = `${p.name} ${q.key}: ${q.text.slice(0, 90)}`;
    if (q.resolution === "open") g.open.items.push({ text: label, href });
    if (q.resolution === "mapped" && !q.src.length && !q.operation && q.required === false) g.mappedNoSrc.items.push({ text: label, href });
    if (q.resolution === "mapped" && q.src.length > 1 && !q.operation) g.multi.items.push({ text: `${label} [${q.src.join(", ")}]`, href });
    if (q.resolution === "mapped" && q.operation && !isImplemented(q.operation)) g.unimpl.items.push({ text: `${q.operation} — ${label}`, href });
    if (q.resolution === "mapped" && q.operation === "map-options") {
      const miss = vmMissing(q);
      if (!Object.keys(q.value_map || {}).length) g.vmap.items.push({ text: `${label}: no translations (not exported)`, href });
      else if (miss.length) g.vmap.items.push({ text: `${label}: ${miss.length} not translated (${miss.slice(0, 4).join(" · ")}${miss.length > 4 ? " …" : ""})`, href });
    }
    if (q.resolution === "mapped" && q.operation === "set-value" && !q.value) g.vmap.items.push({ text: `${label}: no value (not exported)`, href });
    if (q.condition_raw && !q.conditions.length) g.cond.items.push({ text: `${p.name} ${q.key}: “${q.condition_raw}”`, href });
    if (/^CHECK/.test(q.note || "")) g.flagged.items.push({ text: `${p.name} ${q.key}: ${q.note}`, href });
    if (q.decided_by === "suggestion") g.suggested.items.push({ text: `${p.name} ${q.key}: ${q.note || q.src.join(", ")}`, href });
    const qop = q.resolution === "mapped" && q.operation ? opByKey(q.operation) : null;
    if (qop && opArityProblem(qop, q.src.length)) g.opArity.items.push({ text: `${label}: ${opArityProblem(qop, q.src.length)} [${q.src.join(", ")}]`, href });
    if (qop && !opAllowed(qop, p)) g.opPlatform.items.push({ text: `${q.operation} — ${label}`, href });
    if (q.resolution === "mapped") for (const k of q.src) if (itemFields(k).length && !chosenFields(q, k) && (q.list || q.src.length === 1)) g.fieldsOpen.items.push({ text: `${label} [${k}]`, href });
    if (q.list?.suggested) g.fieldsSuggested.items.push({ text: `${p.name} ${q.key}: ${fieldsSummary(q, q.list.key)}`, href });
    if (q.category === "legal" && !(q.consents || []).length) g.legalOpen.items.push({ text: label, href });
    const agrees = (q.consents || []).some((c) => ["agreement", "consent", "certification", "commitment", "marketing"].includes(c.kind));
    if (q.resolution === "mapped" && agrees && q.src.some((k) => ["legal-consent", "legal-agreement"].includes(k))) g.consentMapped.items.push({ text: label, href });
    if (q.resolution === "on-platform") for (const c of q.consents || []) if ((c.docs || []).length && !(c.passages || []).length) g.consentNoPassages.items.push({ text: `${label}: ${c.text}`, href });
    if (q.resolution === "mapped" && q.relation === "finer") g.finer.items.push({ text: `${label} [${q.src.join(", ")}]`, href });
    if (q.live_key && q.live_key_suggested) g.liveSuggested.items.push({ text: `${label} ↔ ${q.live_key}`, href });
    if (q.constraints_suggested && hasRules(q.constraints)) g.consSuggested.items.push({ text: `${p.name} ${q.key}: ${limitParts(q.constraints).join(", ")}`, href });
    if (q.resolution !== "mapped") continue;
    for (const k of q.src) { const inner = [...descendants(k)].filter((d) => q.src.includes(d)); if (inner.length) g.double.items.push({ text: `${label}: ${k} and its narrower ${inner.join(", ")}`, href }); }
    // a yes/no plus its details, or a choice plus its "other" text, is one answer at the same level
    const stemOf = (k) => k.replace(/-(binary|other|text|date|selection|type)$/, "");
    if (q.src.length > 1 && (q.relation || "same") === "same" && new Set(q.src.map(stemOf)).size > 1) g.multiSame.items.push({ text: `${label} [${q.src.join(", ")}]`, href });
    const m = q.src.length === 1 && !q.operation ? mainByKey(q.src[0]) : null;
    if (m && !optsFromPlatform(m) && typeClass(m.input_type) !== typeClass(q.input_type)) g.typeMismatch.items.push({ text: `${label}: ${q.input_type} ← ${m.key} (${m.input_type})`, href });
    if (m && !optsFromPlatform(m) && q.options.length && (m.options || []).length) {
      const missing = q.options.filter((o) => !m.options.some((x) => norm(x) === norm(o)));
      if (missing.length) g.optsUncovered.items.push({ text: `${label} ← ${m.key}: ${missing.slice(0, 6).join(" · ")}${missing.length > 6 ? ` (+${missing.length - 6})` : ""}`, href });
    }
    if (m && m.category !== q.category) g.catMismatch.items.push({ text: `${label}: ${CAT_LABELS[q.category] || q.category} ← ${m.key} (${CAT_LABELS[m.category] || m.category})`, href });
  }
  const LIVE_KINDS = { new: "new on the live form", missing: "not seen on the live form", text: "wording", required: "required",
    type: "type", options: "options", limit: "limit", condition: "condition" };
  const shown = new Set(shownPlatforms().map((p) => p.slug));
  for (const [slug, e] of Object.entries(S.live?.platforms || {})) {
    if (!shown.has(slug)) continue;
    const pname = platformBySlug(slug)?.name || slug;
    if (e.status !== "ok") { g.live.items.push({ text: `${pname}: formwatch status ${e.status}${e.detail ? ` (${e.detail.slice(0, 80)})` : ""}`, href: `#/platform/${slug}` }); continue; }
    if (e.url_differs) g.live.items.push({ text: `${pname}: formwatch watches ${e.url}`, href: `#/platform/${slug}` });
    for (const i of e.items) {
      if (!LIVE_KINDS[i.kind] || i.kind === "condition") continue;  // conditions are in the report only
      g.live.items.push({ text: `${pname}${i.key ? ` ${i.key}` : ""} — ${LIVE_KINDS[i.kind]}: ${String(i.text).slice(0, 70)}${i.kind === "new" || i.kind === "missing" ? "" : ` (${i.detail.slice(0, 90)})`}`,
        href: `#/platform/${slug}${i.key ? `?q=${encodeURIComponent(i.key)}` : ""}` });
    }
  }
  const lg = S.live?.legal;
  for (const c of lg?.unmatched || []) g.liveLegal.items.push({ text: `not in Legal documents: ${c.url} (linked from ${c.linked_from.join("; ").slice(0, 90)})`, href: "#/legal" });
  for (const d of lg?.no_longer_linked || []) g.liveLegal.items.push({ text: `no longer linked from a form: ${d.title}`, href: "#/legal" });
  for (const c of lg?.failed || []) g.liveLegal.items.push({ text: `formwatch could not capture ${c.url}: ${c.status}`, href: "#/legal" });
  for (const d of legalDocs()) {
    const vs = (S.legalHistory || {})[d.id] || []; const newest = vs[vs.length - 1];
    if (!newest) continue;
    const href = `#/legal/${encodeURIComponent(d.id)}?view=diff`;
    for (const p of d.passages || []) {
      const st = (S.passageStatus || {})[d.id]?.[p.id];
      if (st === "changed" || st === "missing") g.legalChanged.items.push({ text: `${d.title}: passage “${p.label || p.id}” ${st === "changed" ? "reads differently" : "is gone"} in the newest version`, href: `#/legal/${encodeURIComponent(d.id)}?p=${encodeURIComponent(p.id)}` });
    }
    if (d.reviewed && d.reviewed.sha256 !== newest.sha256) g.legalChanged.items.push({ text: `${d.title}: new version of ${newest.retrieved} (reviewed ${d.reviewed.date})`, href });
    else if (!d.reviewed && vs.length > 1) g.legalChanged.items.push({ text: `${d.title}: ${vs.length} versions, the newest of ${newest.retrieved}; never reviewed`, href });
  }
  const u = usage();
  for (const m of mains()) {
    const href = `#/main/${encodeURIComponent(m.key)}`;
    if (!KEY_RE.test(m.key)) g.keys.items.push({ text: `“${m.key}” — ${m.text}`, href });
    if (!(u.get(m.key) || []).length) g.unused.items.push({ text: `${m.key} — ${m.text}`, href });
    const o = m.orda || {};
    if (!o.path && !o.term) g.orda.items.push({ text: `${m.key} — ${m.text}${o.proposed ? ` (missing: ${o.proposed})` : ""}`, href });
    const bad = pathProblems(o.path);
    if (bad.length) g.ordaBad.items.push({ text: `${m.key}: ${bad.join("; ")}`, href });
    if (o.suggested) g.ordaSuggested.items.push({ text: `${m.key} — ${o.match}: ${o.path || o.term}`, href });
    if (/CHECK/.test(m.comments || "")) g.flagged.items.push({ text: `${m.key}: ${m.comments}`, href });
    const otherOpt = isChoice(m) ? (m.options || []).find(isOtherLike) : null;
    if (otherOpt && !usersOf(m.key).some((x) => condsOf(x).some((c) => c.question === m.key && (c.values || []).includes(otherOpt)))) g.otherMissing.items.push({ text: `${m.key} — ${otherOpt}${mainByKey(`${m.key}-other`) ? ` (${m.key}-other exists)` : ""}`, href });
    if (optsFromPlatform(m)) {
      if (m.granularity !== "platform-specific") g.optsFrom.items.push({ text: `${m.key}: options from each platform, but one answer for all platforms`, href });
      for (const { p, q } of optionSources(m)) if (isChoice(q) && !q.options.length) g.optsFrom.items.push({ text: `${p.name} ${q.key} ← ${m.key}: a choice without options`, href: `#/platform/${p.slug}?q=${encodeURIComponent(q.key)}` });
    }
    if (ruleOf(m) && m.show_when_suggested) g.swSuggested.items.push({ text: `${m.key}: when ${ruleText(m)}`, href });
    for (const gap of fillGaps(m)) g.fillGap.items.push({ text: fillGapText(m, gap), href: `#/platform/${gap.p.slug}?q=${encodeURIComponent(gap.q.key)}` });
    if (m.parent_suggested && m.parent) g.suggested.items.push({ text: `${m.key}: parent ${m.parent}`, href });
    if (m.checklist_suggested && (m.checklist || []).length) g.suggested.items.push({ text: `${m.key}: checklist ${m.checklist.join(", ")}`, href });
    if (m.prefill_suggested && m.prefill) g.suggested.items.push({ text: `${m.key}: prefill from ${prefillLabel(m.prefill)}`, href });
    for (const c of limitConflicts(m)) g.limitConflict.items.push({ text: `${m.key}: ${c}`, href });
    const sug = [...(m.tips || []), ...(m.cards || [])].filter(isSuggested).length;
    if (sug) g.helpSuggested.items.push({ text: `${m.key}: ${sug} suggested`, href });
    const nPlat = new Set((u.get(m.key) || []).map((x) => x.p.slug)).size;
    if (nPlat >= 3 && !m.help && !(m.tips || []).length && !(m.cards || []).length) g.noHelp.items.push({ text: `${m.key} — ${m.text} (${nPlat} platforms)`, href });
  }
  for (const st of flowSteps()) {
    const sug = [...(st.tips || []), ...(st.cards || [])].filter(isSuggested).length;
    if (sug) g.helpSuggested.items.push({ text: `Wizard section ${st.label}: ${sug} suggested`, href: "#/flow" });
    if (st.pages.length > 1 && st.pages.some((pg) => !(pg.title || "").trim())) g.pageTitles.items.push({ text: `${st.label}: ${st.pages.length} pages, ${st.pages.filter((pg) => !(pg.title || "").trim()).length} without a title`, href: "#/flow" });
    if (!st.pages.some((pg) => pg.questions.length)) g.emptySteps.items.push({ text: `${st.label} (${st.key})`, href: "#/flow" });
  }
  for (const m of mains().filter(isList)) {
    const href = `#/main/${encodeURIComponent(m.key)}`;
    const qs = platforms().flatMap((p) => p.questions.filter((q) => q.resolution === "mapped").map((q) => ({ p, q })));
    for (const k of listItems(m)) {
      if (!qs.some(({ q }) => (chosenFields(q, m.key) || []).includes(k) || q.src.includes(k))) g.itemsUnused.items.push({ text: `${m.key}: ${k}`, href });
      const { like, prefill } = likeChain(k);
      if (m.link_people && !(like && prefill)) g.likeBroken.items.push({ text: `${m.key}: ${k} ${like ? `≈ ${like.key}, which has no prefill` : "has no like"}`, href });
    }
    const caps = qs.filter(({ q }) => listQ(q, m.key)?.max).map(({ p, q }) => ({ p, q, max: q.list.max }));
    const low = caps.sort((a, b) => a.max - b.max)[0];
    if (low && !(m.card?.max && m.card.max <= low.max)) g.listMax.items.push({ text: `${m.key}: the card allows ${m.card?.max || "any number of"} entries; ${low.p.name} ${low.q.key} takes at most ${low.max}`, href });
  }
  for (const m of mains()) if (!placeOf(m.key) && !listOf(m.key)) g.notInFlow.items.push({ text: `${m.key} — ${m.text}`, href: `#/main/${encodeURIComponent(m.key)}` });
  for (const c of S.data.categories || []) {
    if (!mains().some((m) => m.category === c.key) && !platforms().some((p) => p.questions.some((q) => q.category === c.key))) g.emptyGroups.items.push({ text: `${c.label} (${c.key})`, href: "#/categories" });
  }
  return g;
}

/* ---------- status, save, export ---------- */
function setStatus(text, cls = "") { const el = $("#status"); el.textContent = text; el.className = `status ${cls}`; }
function markDirty() {
  refreshCategories();
  S.dirty = true; $("#save").disabled = false; setStatus("Unsaved changes", "dirty"); updateIssueCount();
}
function updateIssueCount() {
  const g = issues();
  const n = g.errors.items.length + g.open.items.length + g.multi.items.length + g.cond.items.length + g.keys.items.length + g.ordaBad.items.length + g.flagged.items.length + g.fieldsOpen.items.length
    + g.double.items.length + g.limitConflict.items.length;
  $("#issue-count").textContent = n || "";
}
async function save() {
  const errs = validate();
  if (errs.length) { S.lastErrors = errs.map((e) => e.text); location.hash = "#/issues"; setStatus(`${errs.length} errors — not saved`, "error"); return; }
  setStatus("Saving…");
  const res = await fetch("/api/data", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data: S.data, mtime: S.mtime }) });
  const body = await res.json().catch(() => ({}));
  if (res.ok) {
    S.mtime = body.mtime; S.dirty = false; $("#save").disabled = true;
    setStatus(`Saved ${new Date().toLocaleTimeString()}`);
  } else {
    setStatus(res.status === 409 ? "Conflict — not saved" : "Not saved", "error");
    showDialog(`<h2>Not saved</h2><p>${esc(body.error || res.statusText)}</p>${(body.errors || []).length ? `<pre>${esc(body.errors.join("\n"))}</pre>` : ""}`);
  }
}
async function runExport() {
  if (S.dirty) { showDialog("<h2>Save first</h2><p>The export reads the saved file. Save your changes, then export.</p>"); return; }
  setStatus("Exporting…");
  const res = await fetch("/api/export", { method: "POST" });
  const body = await res.json();
  setStatus(body.ok ? "Exported to mappings/export/" : "Export failed", body.ok ? "" : "error");
  showDialog(`<h2>Export ${body.ok ? "written to mappings/export/" : "failed"}</h2><pre>${esc(body.output)}</pre>`);
}
function showDialog(html) { $("#dialog-body").innerHTML = html; $("#dialog").showModal(); }

/* ---------- router ---------- */
// Scroll positions: elements with data-keep-scroll (sidebar, matrix) per view, the page per hash.
function saveScroll() {
  if (S.view === null) return;
  document.querySelectorAll("[data-keep-scroll]").forEach((el) => { S.scroll[`${S.view}:${el.dataset.keepScroll}`] = [el.scrollLeft, el.scrollTop]; });
  S.scroll[`page:${S.hash}`] = window.scrollY;
  store.set("sessionStorage", "mapper.scroll", S.scroll);
}
function restoreScroll(view, sameHash, pageY) {
  document.querySelectorAll("[data-keep-scroll]").forEach((el) => {
    const [x, y] = S.scroll[`${view}:${el.dataset.keepScroll}`] || [0, 0];
    el.scrollLeft = x; el.scrollTop = y;
    // keep the current item visible in a sidebar
    const cur = el.querySelector('[aria-current="page"]');
    if (cur && (cur.offsetTop < el.scrollTop || cur.offsetTop + cur.offsetHeight > el.scrollTop + el.clientHeight))
      el.scrollTop = cur.offsetTop - el.clientHeight / 3;
  });
  window.scrollTo(0, sameHash ? pageY : (S.scroll[`page:${location.hash}`] || 0));
}
function route() {
  if (!S.data) return; // a hash change before the data has loaded: init() routes once it has
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const parts = path.split("/").map(decodeURIComponent);
  const params = new URLSearchParams(query || "");
  // Overview and Granularity are gone: old links open MAIN questions
  const view = ["", "overview", "granularity"].includes(parts[0]) ? "main" : parts[0];
  const pageY = window.scrollY; const sameHash = S.hash === location.hash;
  saveScroll();
  document.querySelectorAll(".tabs a").forEach((a) => { if (a.dataset.tab === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  S.reg = []; S.previews = new Map();
  const views = { platform: renderPlatform, main: renderMain, operations: renderOperations,
    categories: renderCategories, flow: renderFlow, profile: renderProfile, legal: renderLegal, issues: renderIssues,
    live: renderLive };  // renderLive: live.js
  (views[view] || renderMain)(view in views ? parts[1] : undefined, params);
  S.view = view; S.hash = location.hash;
  restoreScroll(view, sameHash, pageY);
  const focus = params.get("q");
  if (focus && !sameHash) {
    const el = document.getElementById(`q-${focus}`);
    if (el) { el.scrollIntoView({ block: "center" }); el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1600); }
  }
}

/* ---------- Platform view ---------- */
function renderPlatform(slug, params) {
  const p = platformBySlug(slug) || shownPlatforms()[0];
  if (params.get("res")) S.f.pRes = params.get("res");
  let lastRoute = null;
  const side = orderedPlatforms().map((x) => {
    const c = progress(x);
    const head = routeOf(x) !== lastRoute ? `<div class="side-head">${esc(ROUTE_LABELS[routeOf(x)])}</div>` : "";
    lastRoute = routeOf(x);
    const sv = (x.services || []).map((v) => v.name).filter((n) => n !== x.name);
    return `${head}<a href="#/platform/${x.slug}" ${x === p ? 'aria-current="page"' : ""}><span>${esc(x.name)}${x.provider && x.provider !== x.name ? ` <span class="small muted">(${esc(x.provider)})</span>` : ""}${sv.length ? `<br><span class="small muted">${esc(sv.join(", "))}</span>` : ""}</span>
      <span class="side-badges">${c.open ? `<span class="badge danger" title="open">${c.open}</span>` : ""} <span class="badge ${c.total && c.done === c.total ? "success" : ""}" title="mapping: reviewed / questions idat handles">${c.done}/${c.total}</span>
        ${c.hand.total ? `<span class="badge small-badge ${c.hand.complete === c.hand.total ? "success" : "warning"}" title="${esc(handoverTitle(c.hand))}">${icon("external-link", "icon-xs")}${c.hand.complete}/${c.hand.total}</span>` : ""}</span></a>`;
  }).join("");
  const c = progress(p);
  const bar = ["mapped", "platform-specific", "on-platform", "not-needed", "open"].map((r) => `<span style="width:${(100 * c[r]) / c.all}%;background:${RES_COLORS[r]}" title="${RES_LABELS[r]}: ${c[r]}"></span>`).join("");
  const po = reg(p);
  app().innerHTML = `
    <div class="split">
      <nav class="card sidelist" aria-label="Platforms" data-keep-scroll="side">${side}</nav>
      <section class="edit" style="gap:var(--sp-md)">
        <div class="card"><div class="card-body">
          <div class="toolbar"><h1 class="grow">${esc(p.name)}</h1>
            <span class="badge ${routeOf(p) === "art40-12" ? "" : "warning"}">${esc(ROUTE_LABELS[routeOf(p)])}</span>
            ${routeOf(p) !== "art40-12" ? "" : p.idat_fixture ? `<span class="badge info" title="exported to fixtures/vlopses/${esc(p.idat_fixture)}.json">idat: ${esc(p.idat_fixture)}.json</span>` : `<span class="badge">not in idat yet</span>`}
            ${p.modality ? `<span class="badge">${esc(p.modality)}</span>` : ""}
            ${p.account_required ? `<span class="badge warning">account required</span>` : ""}
            ${p.updated_from ? `<span class="badge info" title="questions corrected from this source; a workbook re-import leaves them alone">updated from ${esc(p.updated_from)}</span>` : ""}</div>
          <div class="toolbar small">${p.info_url ? `<a href="${esc(p.info_url)}" target="_blank" rel="noopener">Platform information ↗</a>` : ""}
            ${p.form_url ? `<a href="${esc(p.form_url)}" target="_blank" rel="noopener">Application form ↗</a>` : ""}</div>
          ${p.comments ? `<p class="small muted">${esc(p.comments)}</p>` : ""}
          ${routeOf(p) === "art40-12" ? platformMetaHtml(p, po) + servicesHtml(p, po) : ""}
          ${routeOf(p) !== "art40-12" ? (S.data.checklists || []).filter((c) => c.route === routeOf(p)).map((c) => `<p class="small">One form for all Art. 40(4) applications. Supporting documentation:
            <a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)} (v${esc(c.version)}) ↗</a>. Each question lists the checklist items of its MAIN question(s).</p>`).join("") : ""}
          <div class="toolbar"><div class="progress grow">${bar}</div>
            <span class="small">${c.done}/${c.total} reviewed · ${c.mapped} mapped · ${c["platform-specific"]} platform-specific · ${c["not-needed"]} not needed · ${c.open} open${c.hand.total ? ` · ${c.hand.total} on the platform
              (<a href="#/legal?handover=${encodeURIComponent(p.slug)}" title="${esc(handoverTitle(c.hand))}">handover: ${c.hand.complete} complete</a>${c.hand.ready < c.hand.total ? `, ${c.hand.total - c.hand.ready} missing items or clauses` : ""}${c.hand.reviewed < c.hand.total ? `, ${c.hand.total - c.hand.reviewed} not reviewed` : ""})` : ""}</span></div>
          <label class="field">Platform notes<textarea rows="1" data-o="${po}" data-f="comments">${esc(p.comments)}</textarea></label>
        </div></div>
        <div class="toolbar">
          <input type="search" placeholder="Search questions" value="${esc(S.f.pSearch)}" data-filter="pSearch" aria-label="Search questions">
          <select data-filter="pRes" aria-label="Resolution"><option value="">All resolutions</option>
            ${S.enums.resolutions.map((r) => `<option value="${r}" ${S.f.pRes === r ? "selected" : ""}>${RES_LABELS[r]}</option>`).join("")}</select>
          <label class="check"><input type="checkbox" data-filter="pTodo" ${S.f.pTodo ? "checked" : ""}> Not reviewed only</label>
          <span class="grow"></span>
          <button type="button" class="btn" data-a="review-all" data-p="${po}">Mark visible as reviewed</button>
          <button type="button" class="btn" data-a="pq-add" data-after="" data-p="${po}" title="Insert a question at the top; every key moves up by one">+ question at the top</button>
        </div>
        <div class="qlist" id="qlist" data-p="${po}">${qlistHtml(p)}</div>
      </section>
    </div>`;
}
function visibleQuestions(p) {
  const s = S.f.pSearch.toLowerCase();
  return p.questions.filter((q) => (!S.f.pRes || q.resolution === S.f.pRes) && (!S.f.pTodo || (q.review !== "done" && q.resolution !== "not-needed"))
    && (!s || q.key.toLowerCase().includes(s) || q.text.toLowerCase().includes(s) || q.src.some((k) => k.includes(s))));
}
function qlistHtml(p) {
  let section = null; const out = [];
  for (const q of visibleQuestions(p)) {
    if (q.section && q.section !== section) { section = q.section; out.push(`<h3 class="muted" style="margin-top:var(--sp-xs)">${esc(section)}</h3>`); }
    out.push(qrowHtml(p, q));
  }
  return out.join("") || `<p class="muted">No questions match.</p>`;
}
function qrowHtml(p, q) {
  const o = reg(q); const po = reg(p);
  const ref = `data-o="${o}" data-p="${po}"`;
  const multiNoOp = q.resolution === "mapped" && q.src.length > 1 && !q.operation;
  const unimpl = q.resolution === "mapped" && q.operation && !isImplemented(q.operation);
  const seg = S.enums.resolutions.map((r) => `<button type="button" aria-pressed="${q.resolution === r}" data-a="res" data-res="${r}" ${ref}>${RES_LABELS[r]}</button>`).join("");
  const op = q.operation ? opByKey(q.operation) : null;
  const arity = q.resolution === "mapped" && op ? opArityProblem(op, q.src.length) : "";
  const offPlatform = q.resolution === "mapped" && op && !opAllowed(op, p);
  const chips = q.src.map((k, i) => {
    const m = mainByKey(k);
    return `<span class="chip ${m ? "" : "unknown"}" title="${esc(m ? m.text : "Unknown MAIN key")}">
      ${i > 0 ? `<button type="button" title="Move left" aria-label="Move ${esc(k)} left" data-a="src-left" data-i="${i}" ${ref}>‹</button>` : ""}
      ${opInputLabel(op, i) ? `<span class="small muted">${esc(opInputLabel(op, i))}:</span>` : ""}<a href="#/main/${encodeURIComponent(k)}">${esc(k)}</a>
      <button type="button" title="Remove" aria-label="Remove ${esc(k)}" data-a="src-del" data-i="${i}" ${ref}>×</button></span>`;
  }).join("");
  const opSel = `<select data-o="${o}" data-f="operation" data-t="nullable" data-rerender="row" aria-label="Operation">
    <option value="">— none —</option>${ops().filter((x) => opAllowed(x, p) || x.key === q.operation).map((x) => `<option value="${esc(x.key)}" ${q.operation === x.key ? "selected" : ""}>${esc(x.key)}${isImplemented(x.key) ? "" : " (not in idat)"}</option>`).join("")}</select>`;
  const conds = q.conditions.map((c, i) => condHtml(p, q, c, i, ref)).join(`<span class="small muted">AND</span>`);
  const meta = [
    `<span class="badge">${esc(q.type_raw || q.input_type)}</span>`,
    q.required === true ? `<span class="badge danger">required</span>` : q.required === false ? `<span class="badge">optional</span>` : `<span class="badge">required: n/a</span>`,
    q.list && q.resolution === "mapped" ? `<span class="badge info" title="mapped to the list ${esc(q.list.key)}: ${esc(LIST_MODE_LABELS[q.list.mode || "joined"])}">list: ${esc(q.list.key)}${q.list.mode === "per-item" ? " · per entry" : ""}</span>` : "",
    `<select class="badge-select" data-o="${o}" data-f="category" data-rerender="row" aria-label="Group" ${CAT_HELP[q.category] ? `title="${esc(CAT_HELP[q.category])}"` : ""}>${S.enums.categories.map((k) => `<option value="${esc(k)}" ${q.category === k ? "selected" : ""}>${esc(CAT_LABELS[k])}</option>`).join("")}${S.enums.categories.includes(q.category) ? "" : `<option selected>${esc(q.category)}</option>`}</select>`,
  ].join("");
  const extra = [
    q.options.length ? `<div><strong>Options:</strong> ${esc(q.options.join(" · "))}</div>` : "",
    q.details ? `<div><strong>Details:</strong> ${esc(q.details)}</div>` : "",
    q.comments ? `<div><strong>Comments:</strong> ${esc(q.comments)}</div>` : "",
    q.linked_docs ? `<div><strong>Linked docs:</strong> ${esc(q.linked_docs)}</div>` : "",
  ].join("");
  return `<article class="qrow res-${q.resolution} ${q.review === "done" ? "done" : ""}" id="q-${esc(q.key)}">
    <div class="edit">
      <div class="qhead"><code class="mkey">${esc(q.key)}</code>${q.origin === "editor"
        ? `<input class="grow" style="flex:1" data-o="${o}" data-f="text" value="${esc(q.text)}" placeholder="question text, as in the platform's form" aria-label="Question text of ${esc(q.key)}"><span class="badge info" title="added in the editor, not in the workbook">added</span>`
        : `<span class="qtext">${esc(q.text)}</span>`}${q.workbook_key ? `<span class="small muted" title="its key in the workbook">(workbook ${esc(q.workbook_key)})</span>` : ""}</div>
      ${q.origin === "editor" ? `<div class="edit-row">
        <label class="small">Type <select data-o="${o}" data-f="input_type" data-rerender="row">${S.enums.input_types.map((t) => `<option ${q.input_type === t ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
        <label class="small">Required <select data-o="${o}" data-f="required" data-t="bool" data-rerender="row"><option value="true" ${q.required === true ? "selected" : ""}>yes</option><option value="false" ${q.required === false ? "selected" : ""}>no</option></select></label>
        <label class="small grow" style="flex:1">Details <input style="width:70%" data-o="${o}" data-f="details" value="${esc(q.details || "")}" placeholder="hint text or limits from the form"></label></div>
        ${["selection", "multi_select"].includes(q.input_type) ? `<label class="field small">Options <span class="muted">(one per line)</span><textarea rows="3" data-o="${o}" data-f="options" data-t="list">${esc((q.options || []).join("\n"))}</textarea></label>` : ""}` : ""}
      <div class="qmeta">${meta}${relBadge(q)}${q.resolution === "mapped" && routeOf(p) === "art40-12" && q.src.some((k) => optsFromPlatform(mainByKey(k))) ? `<span class="badge info" title="idat asks ${esc(q.src.filter((k) => optsFromPlatform(mainByKey(k))).join(", "))} for ${esc(p.name)} with this question's type and options">options from this form</span>` : ""}${q.decided_by === "suggestion" ? `<span class="badge warning">suggestion</span>` : ""}</div>
      ${extra ? `<details open><summary class="small muted">Options, details, comments</summary><div class="qdetails">${extra}</div></details>` : ""}
      ${q.condition_raw ? `<div class="small ${q.conditions.length ? "muted" : "warn-text"}">Workbook condition: “${esc(q.condition_raw)}”${q.conditions.length ? "" : " — not structured yet"}</div>` : ""}
    </div>
    <div class="edit">
      <div class="edit-row"><span class="lbl">Resolution</span><span class="seg" role="group" aria-label="Resolution">${seg}</span></div>
      ${askedForRow(p, q, ref)}
      ${q.resolution === "mapped" ? `
      <div class="edit-row"><span class="lbl">MAIN</span><span class="chips">${chips}
        <span class="suggest-wrap"><input placeholder="add MAIN key…" size="18" autocomplete="off" role="combobox" aria-autocomplete="list" aria-expanded="false"
          data-a-input="src-add" ${ref} aria-label="Add MAIN question"></span></span></div>
      <div class="edit-row"><span class="lbl">Operation</span>${opSel}
        ${multiNoOp ? `<span class="warn-text">several sources need an operation</span>` : ""}
        ${unimpl ? `<span class="warn-text">not implemented in idat</span>` : ""}
        ${arity ? `<span class="warn-text">${esc(arity)}</span>` : ""}
        ${offPlatform ? `<span class="warn-text">assigned to ${esc(op.platforms.map((sl) => platformBySlug(sl)?.name || sl).join(", "))} only</span>` : ""}</div>
      ${valueRows(p, q, ref)}
      ${whenHiddenRows(p, q, ref)}
      ${listRows(q, ref)}
      ${partsRows(q, ref)}` : ""}
      ${consentRows(q, ref)}
      ${q.resolution === "mapped" ? `<div class="edit-row"><span class="lbl">Granularity</span>
        <select data-o="${o}" data-f="relation" data-rerender="row" aria-label="Granularity relative to MAIN">${S.enums.relations.map((r) => `<option value="${r}" ${(q.relation || "same") === r ? "selected" : ""}>${esc(REL_LABELS[r])}</option>`).join("")}</select>
        ${q.relation === "finer" ? `<span class="warn-text">asks more than the MAIN question covers: consider a finer MAIN question</span>` : ""}</div>` : ""}
      ${limitsRow(q, ref)}
      ${liveRow(q, ref)}
      ${routeOf(p) !== "art40-12" && q.resolution === "mapped" ? (() => {
        const refs = [...new Set(q.src.flatMap((k) => mainByKey(k)?.checklist || []))];
        return refs.length ? `<div class="edit-row"><span class="lbl">Checklist</span><span class="chips">${refs.map((r) => `<span class="badge info" title="${esc(checklistItem(r)?.label || "")}">${esc(r)}</span>`).join("")}</span></div>` : "";
      })() : ""}
      ${q.resolution === "platform-specific" ? `<div class="small muted">Asked and answered for ${esc(p.name)} only; not derived from MAIN answers.</div>` : ""}
      ${q.resolution === "on-platform" ? `<div class="small muted">The researcher answers this on ${esc(p.name)}'s own form: idat doesn't collect it, it explains it
        (legal.json “handover”: the items below, their documents and clauses). <a href="#/legal?handover=${encodeURIComponent(p.slug)}">Preview the handover</a></div>` : ""}
      <div class="edit-row"><span class="lbl">Shown if</span><span class="chips">${conds || `<span class="small muted">always</span>`}
        <button type="button" class="btn btn-small" data-a="cond-add" ${ref}>+ condition</button></span></div>
      <div class="edit-row"><span class="lbl">Note</span><input class="grow ${noteClass(q.note)}" style="flex:1" data-o="${o}" data-f="note" value="${esc(q.note)}" aria-label="Note"></div>
      <div class="edit-row"><span class="lbl"></span>
        <label class="check"><input type="checkbox" data-a="review" ${ref} ${q.review === "done" ? "checked" : ""}> Reviewed</label>
        <span class="grow" style="flex:1"></span>
        <button type="button" class="btn btn-small" data-a="main-from-q" ${ref}>New MAIN question from this</button>
        <button type="button" class="btn btn-small" data-a="pq-add" data-after="${esc(q.key)}" ${ref} title="Insert a question after ${esc(q.key)}${sequentialKeys(p) ? "; the keys below move up by one" : ` (key ${esc(suffixKey(p, q.key))})`}">+ question below</button>
        ${q.origin === "editor" ? `<button type="button" class="btn btn-small btn-danger" data-a="pq-delete" ${ref}>Delete</button>` : ""}</div>
    </div></article>`;
}
// A platform question mapped to a list: which items it needs (null = not decided yet, [] = none), whether
// the form asks once for all entries or repeats per entry, and how many entries it takes.
function listRows(q, ref) {
  const keys = q.src.filter((k) => itemFields(k).length);
  if (!keys.length) return "";
  const l = q.list && keys.includes(q.list.key) ? q.list : null;
  if (!l) {
    return `<div class="edit-row"><span class="lbl">List</span><span class="small muted">${esc(keys.join(", "))} is one source of several:
      its entries go into ${q.operation ? `the operation ${esc(q.operation)}` : "the answer"} as a whole.</span></div>`;
  }
  const k = l.key; const c = l.items; const lo = reg(l);
  const cnt = (f, lbl) => `<label class="small">${lbl} <input type="number" min="${f === "min" ? 0 : 1}" style="width:64px" value="${esc(l[f] ?? "")}" placeholder="any"
      data-a-input="list-count" data-o="${lo}" data-f="${f}" data-q="${ref.match(/data-o="(\d+)"/)[1]}" aria-label="${lbl} entries"></label>`;
  return `<div class="edit-row list-row"><span class="lbl" title="what this question takes from each entry of ${esc(k)}">List</span>
    <span class="chips"><a class="chip" href="#/main/${encodeURIComponent(k)}">${esc(k)}</a>
      <span class="seg" role="group" aria-label="How the form asks it">${Object.entries(LIST_MODE_LABELS).map(([mode, label]) =>
        `<button type="button" aria-pressed="${(l.mode || "joined") === mode}" data-a="list-mode" data-k="${esc(k)}" data-mode="${mode}" ${ref}>${esc(label)}</button>`).join("")}</span>
      ${cnt("min", "min")} ${cnt("max", "max")}</span></div>
    <div class="edit-row"><span class="lbl">Entry questions</span><span class="chips">
      ${itemFields(k).map((f) => `<button type="button" class="btn btn-small toggle" aria-pressed="${!!c && c.includes(f.key)}" data-a="fld-toggle" data-k="${esc(k)}" data-fk="${esc(f.key)}" ${ref}>${esc(f.label || f.key)}</button>`).join("")}
      ${c === null ? `<span class="badge warning" title="pick the entry questions this question needs, or “needs none”">not decided</span>` : ""}
      <button type="button" class="btn btn-small btn-ghost" data-a="list-none" data-k="${esc(k)}" ${ref} aria-pressed="${!!c && !c.length}"
        title="for a question that only asks whether there are entries, e.g. “Are you collaborating?”">${c && !c.length ? "needs none ✓" : "needs none"}</button>
      ${l.suggested ? `<span class="badge warning">suggested</span><button type="button" class="btn btn-small" data-a="fields-accept" ${ref}>Accept</button>` : ""}</span></div>`;
}
// A platform question that takes from a composite: the whole answer or only some of its parts (rewrites q.src).
function partsRows(q, ref) {
  const o = ref.match(/data-o="(\d+)"/)[1];
  return partGroups(q).map((r) => {
    const whole = q.src.includes(r);
    const picked = q.src.filter((k) => k !== r && groupOf(r).has(k));
    const open = whole || OPEN_PARTS.get(q)?.has(r);
    const btn = (k) => {
      const m = mainByKey(k); const depth = ancestors(m).indexOf(r) + 1; const on = q.src.includes(k);
      const cov = on ? null : coveredBy(q, k);
      return `<button type="button" class="btn btn-small toggle part ${cov ? "covered" : ""}" aria-pressed="${on}" data-a="part-toggle" data-k="${esc(r)}" data-pk="${esc(k)}" ${ref}
        title="${esc(m.text)}${cov ? ` (included in ${esc(cov)})` : ""}">${depth > 1 ? "› " : ""}${esc(k)}</button>`;
    };
    return `<div class="edit-row parts-row"><span class="lbl" title="narrower questions of ${esc(r)}">Parts</span>
      <details class="parts" data-parts-o="${o}" data-parts-root="${esc(r)}" ${open ? "open" : ""}>
        <summary><a class="chip" href="#/main/${encodeURIComponent(r)}">${esc(r)}</a>
          <span class="small muted">${whole ? "whole answer: pick parts to take only those" : `only ${esc(picked.join(", "))}`}</span></summary>
        <span class="chips">
          <button type="button" class="btn btn-small toggle" aria-pressed="${whole}" data-a="part-whole" data-k="${esc(r)}" ${ref}
            title="take ${esc(r)} whole, composed from all its parts">whole answer</button>
          ${partsOf(r).map(btn).join("")}</span></details></div>`;
  }).join("");
}
/* ---------- providers and platforms (services) of a form ---------- */
// A form can cover several designated platforms ("services": {key, name, option}) of one provider (Google: Maps, Play,
// Search, Shopping). With a "service_question" (Google G1) each selected platform is its own application on the form,
// with that question answered by the platform's option; without, one application covers all selected platforms (Meta).
// A question asked for some platforms only lists them in q.services (absent = all, [] = none).
const svcOf = (p) => p.services || [];
// idat's Vlopse fields of a form (export: seed/vlopses.json). Logos are idat icon names (logo-…), "" = first letter.
const opt = (value, label, current) => `<option value="${esc(value)}" ${current === value ? "selected" : ""}>${esc(label)}</option>`;
function logoPreview(name, fallback) {
  return name && (S.enums.icons || []).includes(name) ? icon(name, "icon-lg") : `<span class="hcard-logo" aria-hidden="true">${esc((fallback || "?").charAt(0))}</span>`;
}
function platformMetaHtml(p, po) {
  const types = S.enums.platform_types || {}; const mods = S.enums.modalities || {};
  const ar = p.account_required === true ? "true" : p.account_required === false ? "false" : "";
  return `<details class="small" ${p.meta_suggested || !p.platform_type ? "open" : ""}><summary>Platform in idat:
      ${logoPreview(p.logo, p.name)} <strong>${esc(types[p.platform_type] || "no type")}</strong>${p.operator ? ` · ${esc(p.operator)}` : ""}
      ${p.meta_suggested ? ` <span class="badge warning">suggestion</span>` : ""}</summary>
    <p class="muted">idat's record of this form (Vlopse, exported to <code>seed/vlopses.json</code>): the platform picker groups by type and shows the logo.
      Logos are names from idat's <code>idat/assets/icons/allowlist.json</code> (<code>logo-…</code>); empty shows the first letter.</p>
    <div class="edit-row">
      <label>Operator <input size="34" data-o="${po}" data-f="operator" data-rerender="view" value="${esc(p.operator || "")}" placeholder="legal entity, e.g. TikTok Technology Limited"></label>
      <label>Type <select data-o="${po}" data-f="platform_type" data-rerender="view">${opt("", "—", p.platform_type || "")}${Object.entries(types).map(([k, l]) => opt(k, l, p.platform_type)).join("")}</select></label>
      <label>Logo <input size="18" list="icon-names" data-o="${po}" data-f="logo" data-rerender="view" value="${esc(p.logo || "")}" placeholder="logo-…"></label>
    </div>
    <div class="edit-row">
      <label>How to apply <select data-o="${po}" data-f="modality" data-rerender="view">${Object.entries(mods).map(([k, l]) => opt(k === "unknown" ? "" : k, l, p.modality || "")).join("")}</select></label>
      <label>Account required <select data-o="${po}" data-f="account_required" data-t="tribool" data-rerender="view">${opt("", "unknown", ar)}${opt("true", "yes", ar)}${opt("false", "no", ar)}</select></label>
    </div>
    <div class="edit-row">
      <label class="grow">Application link <input style="width:100%" data-o="${po}" data-f="form_url" data-rerender="view" value="${esc(p.form_url || "")}" placeholder="web form URL, or the e-mail address for modality e-mail"></label>
      <label class="grow">Platform information <input style="width:100%" data-o="${po}" data-f="info_url" data-rerender="view" value="${esc(p.info_url || "")}" placeholder="URL"></label>
    </div>
    ${p.meta_suggested ? `<div><button type="button" class="btn btn-small" data-a="meta-accept" data-o="${po}">Mark as checked</button>
      <span class="muted">drafted by tools/platform_meta.py; check the operator against the designation decision</span></div>` : ""}</details>`;
}
function servicesHtml(p, po) {
  const svcs = svcOf(p); const sq = p.service_question ? p.questions.find((q) => q.key === p.service_question) : null;
  const choice = p.questions.filter((q) => ["selection", "multi_select"].includes(q.input_type));
  const rows = svcs.map((v, i) => { const vo = reg(v);
    return `<tr><td><input size="16" class="mono" value="${esc(v.key)}" data-a-input="svc-key" data-i="${i}" data-p="${po}" aria-label="Key of ${esc(v.name)}"></td>
      <td><input size="20" data-o="${vo}" data-f="name" data-rerender="view" value="${esc(v.name)}" aria-label="Name"></td>
      ${sq ? `<td><select data-o="${vo}" data-f="option" data-rerender="view" aria-label="${esc(sq.key)} answer for ${esc(v.name)}"><option value="">—</option>${(sq.options || []).map((x) => `<option ${v.option === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></td>` : ""}
      <td><select data-o="${vo}" data-f="platform_type" data-rerender="view" aria-label="Type of ${esc(v.name)} in idat">${opt("", `as the form (${(S.enums.platform_types || {})[p.platform_type] || "—"})`, v.platform_type || "")}${Object.entries(S.enums.platform_types || {}).map(([k, l]) => opt(k, l, v.platform_type)).join("")}</select></td>
      <td>${logoPreview(v.logo || p.logo, v.name)} <input size="14" list="icon-names" data-o="${vo}" data-f="logo" data-rerender="view" value="${esc(v.logo || "")}" placeholder="${esc(p.logo || "logo-…")}" aria-label="Logo of ${esc(v.name)} in idat"></td>
      <td class="small muted">${p.questions.filter((q) => !q.services || q.services.includes(v.key)).length} questions</td>
      <td><button type="button" class="btn btn-small btn-ghost" data-a="svc-del" data-i="${i}" data-p="${po}" aria-label="Remove ${esc(v.name)}">×</button></td></tr>`; }).join("");
  return `<details class="small" ${svcs.length ? "open" : ""}><summary>Provider and platforms: <strong>${esc(p.provider || p.name)}</strong> · ${esc(svcs.map((v) => v.name).join(", ") || `${p.name} only`)}</summary>
    <p class="muted">The designated platforms this form is for (what researchers choose in idat). With a <strong>service question</strong> each chosen platform
      is its own application on this form, with that question answered for it; without, one application covers all chosen platforms. On a question,
      <em>Asked for</em> limits it to some platforms.</p>
    <div class="edit-row"><label>Provider <input size="16" data-o="${po}" data-f="provider" data-rerender="view" value="${esc(p.provider || "")}" placeholder="${esc(p.name)}"></label>
      ${svcs.length ? `<label>Service question <select data-a-input="svc-question" data-p="${po}"><option value="">none: one application for all</option>${choice.map((q) =>
        `<option value="${esc(q.key)}" ${p.service_question === q.key ? "selected" : ""}>${esc(q.key)} — ${esc(q.text.slice(0, 60))}</option>`).join("")}</select></label>` : ""}</div>
    ${svcs.length ? `<table class="small"><thead><tr><th>Key</th><th>Name</th>${sq ? `<th>${esc(sq.key)} answer</th>` : ""}<th>Type in idat</th><th>Logo</th><th></th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    <div><button type="button" class="btn btn-small" data-a="svc-add" data-p="${po}">+ platform</button>
      ${svcs.length ? "" : `<span class="muted">none: the form is for ${esc(p.name)} only</span>`}</div></details>`;
}
// "Asked for" on a question of a form with several platforms
function askedForRow(p, q, ref) {
  const svcs = svcOf(p); if (svcs.length < 2) return "";
  if (q.key === p.service_question) return `<div class="edit-row"><span class="lbl">Asked for</span><span class="small muted">answered by the chosen platform (one application each)</span></div>`;
  return `<div class="edit-row"><span class="lbl">Asked for</span><span class="chips">
    <button type="button" class="btn btn-small toggle" aria-pressed="${!q.services}" data-a="q-svc" data-k="" ${ref}>all</button>
    ${svcs.map((v) => `<button type="button" class="btn btn-small toggle" aria-pressed="${!q.services || q.services.includes(v.key)}" data-a="q-svc" data-k="${esc(v.key)}" ${ref}>${esc(v.name)}</button>`).join("")}
    ${q.services && !q.services.length ? `<span class="small muted">none of these platforms (not exported)</span>` : ""}</span></div>`;
}

/* ---------- adding platform questions ---------- */
// Keys are the platform's prefix and the position (AE1, AE2 …): a question added in the editor ("origin": "editor")
// renumbers the ones below, and every reference follows (conditions, limit cards drafted from them). A workbook
// question whose key changes keeps its workbook key ("workbook_key"), so a workbook re-import still matches it.
const keyPrefix = (p) => (p.questions.map((q) => /^([A-Za-z]+)\d+$/.exec(q.key)).find(Boolean) || [null, p.slug.slice(0, 2).toUpperCase()])[1];
// keys that are exactly prefix + position: inserting renumbers. Otherwise (suffixed keys such as G24a, or a form
// updated from another source than the workbook) a new question gets a suffix key after the one before it.
const sequentialKeys = (p) => !p.updated_from && p.questions.every((q, i) => q.key === "" || q.key === `${keyPrefix(p)}${i + 1}`);
function suffixKey(p, after) {
  const base = after ? after.replace(/[a-z]+$/, "") : `${keyPrefix(p)}0`; const taken = new Set(p.questions.map((q) => q.key));
  const from = after && /[a-z]$/.test(after) ? after.charCodeAt(after.length - 1) + 1 : 97;
  for (let c = from; c <= 122; c++) if (!taken.has(base + String.fromCharCode(c))) return base + String.fromCharCode(c);
  return `${base}-${Date.now() % 1000}`;
}
function renumber(p) {
  const pre = keyPrefix(p); const map = new Map();
  p.questions.forEach((q, i) => { if (q.key !== `${pre}${i + 1}`) map.set(q, `${pre}${i + 1}`); });
  const byOld = new Map([...map].map(([q, k]) => [q.key, k]));
  for (const q of p.questions) for (const c of q.conditions || []) if (byOld.has(c.question_id)) c.question_id = byOld.get(c.question_id);
  for (const [q, k] of map) {
    if (q.origin !== "editor" && !q.workbook_key && q.key) q.workbook_key = q.key;
    q.key = k; if (q.workbook_key === k) delete q.workbook_key;
  }
  const pre2 = `${p.slug}:`; const sub = (k) => byOld.get(k) || k;
  for (const m of mains()) {
    for (const c of m.cards || []) if ((c.from_limits || "").startsWith(pre2)) {
      c.from_limits = pre2 + sub(c.from_limits.slice(pre2.length));
      c.footer = (c.footer || "").replace(/\(([A-Za-z]+\d+)\)/g, (_, k) => `(${sub(k)})`);
    }
    if (m.limit_cards_rejected) m.limit_cards_rejected = m.limit_cards_rejected.map((r) => (r.startsWith(pre2) ? pre2 + sub(r.slice(pre2.length)) : r));
  }
  return byOld.size;
}
function rerenderRow(p, q) {
  const el = document.getElementById(`q-${q.key}`);
  if (el) el.outerHTML = qrowHtml(p, q);
}

/* ---------- MAIN question view ---------- */
// A collapsible card. Which sections are closed is remembered (localStorage) for every MAIN question.
function section(id, title, extra, body) {
  return `<details class="card section" data-section="${id}" ${S.closed.has(id) ? "" : "open"}>
    <summary><h2 class="grow">${title}</h2>${extra || ""}</summary><div class="card-body">${body}</div></details>`;
}
// Groups in the "Used by" table: platform questions mapped directly start open, attribute groups start folded.
const usedGroupOpen = (id) => (id.startsWith("used-attr-") ? S.opened.has(id) : !S.closed.has(id));
function renderMain(key) {
  const m = mainByKey(key) || mains()[0];
  const u = usage();
  const s = S.f.mSearch.toLowerCase();
  // a question asked only while others have given values is listed under the question of its first condition
  // when both are in the same group; otherwise (and for its other conditions) the condition is shown as text
  const hits = (x) => !s || x.key.toLowerCase().includes(s) || x.text.toLowerCase().includes(s);
  const sameGroup = (x) => { const c = controllerOf(x); return !!c && c.category === x.category && !showLoops(x); };
  // items are listed under their list, never under their group or a controlling question
  const kids = (key) => dependentsOf(key).filter((d) => sameGroup(d) && !listOf(d.key));
  const tree = (x, seen = new Set([x])) => kids(x.key).filter((d) => !seen.has(d)).flatMap((d) => { seen.add(d); return [d, ...tree(d, seen)]; });
  const items = (x) => listItems(x).map(mainByKey).filter(Boolean);
  // the sidebar shows the key only; text, condition and use are in the tooltip
  const tip = (x) => { const n = (u.get(x.key) || []).length; return [x.text, ruleOf(x) ? `asked only while ${ruleText(x)}` : "",
    listOf(x.key) ? `entry question of ${listOf(x.key).key}` : "", isList(x) ? `list: ${listItems(x).length} questions per entry` : "",
    n ? `used by ${n} platform question${n === 1 ? "" : "s"}` : "not used by any platform question"].filter(Boolean).join("\n"); };
  const link = (x, depth, item = false) => {
    const shown = depth && !item ? condsOf(x).slice(1) : condsOf(x);
    const hint = shown.length ? ` <span class="small muted">${depth && !item ? (matchOf(x) === "any" ? "or " : "and ") : "when "}${esc(shown.map((c) => c.question).join(matchOf(x) === "any" ? " | " : " & "))}</span>` : "";
    const n = item ? neededBy(listOf(x.key), x.key).length : 0;
    return `<a href="#/main/${encodeURIComponent(x.key)}" ${x === m ? 'aria-current="page"' : ""}
      ${depth ? `class="${item ? "side-item" : "side-child"}" style="padding-left:${12 + depth * 12}px"` : ""} title="${esc(tip(x))}">
      <span>${depth && !item ? "↳ " : ""}${item ? "▪ " : ""}${esc(x.key)}${hint}</span><span>${isList(x) ? `<span class="small muted">${open(x) ? "▾" : "▸"} ${listItems(x).length}</span> ` : ""}${item
        ? `<span class="badge ${n ? "" : "danger"}" title="entry question needed by ${n} platform question${n === 1 ? "" : "s"} via ${esc(listOf(x.key).key)}">${n}</span>`
        : useBadges(u.get(x.key) || [])}</span></a>`;
  };
  // a list shows its items while it or one of them is open, or while the filter matches an item
  const open = (x) => x === m || listOf(m?.key) === x || (!!s && items(x).some(hits));
  const withItems = (x, depth) => link(x, depth) + (isList(x) && open(x) ? items(x).filter((i) => !s || hits(x) || hits(i)).map((i) => link(i, depth + 1, true)).join("") : "");
  const nested = (x, depth, seen) => kids(x.key).filter((d) => !seen.has(d)).map((d) => { seen.add(d); return withItems(d, depth) + nested(d, depth + 1, seen); }).join("");
  const side = S.enums.categories.map((cat) => {
    const list = mains().filter((x) => x.category === cat && !sameGroup(x) && !listOf(x.key) && [x, ...tree(x), ...tree(x).flatMap(items), ...items(x)].some(hits));
    if (!list.length) return "";
    return `<div class="side-head">${esc(CAT_LABELS[cat])}</div>` +
      list.map((x) => withItems(x, 0) + nested(x, 1, new Set([x]))).join("");
  }).join("");
  if (!m) { app().innerHTML = `<p>No MAIN questions. <button class="btn" data-a="main-new">New MAIN question</button></p>`; return; }
  const o = reg(m);
  m.orda = m.orda || newOrda();
  const oo = reg(m.orda);
  const term = m.orda.term ? ordaTerm(m.orda.term) : null;
  const uses = u.get(m.key) || [];
  const listed = [...shownPlatforms().flatMap((p) => p.questions.filter((q) => q.src.includes(m.key)).map((q) => ({ p, q }))),
    ...uses.filter((x) => x.via)];
  const sel = (f, values, labels = {}, attrs = "") => `<select data-o="${o}" data-f="${f}" ${attrs}>${values.map((v) => `<option value="${esc(v)}" ${m[f] === v ? "selected" : ""}>${esc(labels[v] || v)}</option>`).join("")}</select>`;
  const condsText = (q) => q.conditions.length ? q.conditions.map(pcondText).join(" AND ")
    : q.condition_raw ? `“${q.condition_raw}” (not structured)` : "";
  const hasFields = itemFields(m.key).length > 0;

  const questionBody = `
    <label class="field">Question text<input data-o="${o}" data-f="text" value="${esc(m.text)}"></label>
    <div class="grid-2">
      <label class="field">Group${sel("category", S.enums.categories, CAT_LABELS, `data-rerender="view"`)}${catHelpHtml(m.category)}</label>
      ${listOf(m.key) ? `<div class="field">Wizard section <span class="small">asked in the block of <a href="#/main/${encodeURIComponent(listOf(m.key).key)}">${esc(listOf(m.key).key)}</a>, once per entry</span></div>` : `<label class="field">Wizard section <select data-a-input="fl-q-step" data-k="${esc(m.key)}">${(() => { const at = placeOf(m.key);
        return `<option value="" ${at ? "" : "selected"}>— not in the wizard —</option>${flowSteps().map((st) => `<option value="${esc(st.key)}" ${at && at.st === st ? "selected" : ""}>${esc(st.label || st.key)}</option>`).join("")}`; })()}</select>
        ${placeOf(m.key) ? `<span class="small muted">${esc(placeText(placeOf(m.key)))} · <a href="#/flow">order and pages</a></span>` : `<span class="small warn-text">idat does not ask it</span>`}</label>`}
      ${optsFromPlatform(m) ? `<div class="field">Input type <span class="small">from each platform's question (see Options)</span></div>` : `<label class="field">Input type${sel("input_type", S.enums.input_types)}</label>`}
      <label class="field">Answers per platform${sel("granularity", S.enums.granularities, GRAN_LABELS)}
        <span class="small muted">platform-specific: idat lets the researcher give a separate answer for each selected platform (Figma 03.6)</span></label>
      <label class="field">Options <select data-a-input="opts-from" data-o="${o}">
          <option value="" ${optsFromPlatform(m) ? "" : "selected"}>the same for every platform</option>
          <option value="platform" ${optsFromPlatform(m) ? "selected" : ""}>taken from each platform's question</option></select>
        <span class="small muted">from each platform: the platforms offer different choices (accmod); idat asks it per platform with that form's type and options</span></label>
      <label class="field">Status${sel("status", ["draft", "final"])}</label>
    </div>
    ${prefillFieldHtml(m, o)}
    ${optsFromPlatform(m) ? platformOptionsHtml(m) : `<label class="field">Options (one per line)<textarea rows="3" data-o="${o}" data-f="options" data-t="list">${esc((m.options || []).join("\n"))}</textarea></label>`}
    ${showWhenFieldHtml(m, o)}
    <label class="field">Comments<textarea rows="2" data-o="${o}" data-f="comments">${esc(m.comments)}</textarea></label>`;

  const granBody = `
    <p class="small muted">A broader question's answer can be composed from the answers to its narrower questions.
      Platforms that ask the broader question get the composed answer; platforms that ask a narrower one get that part.
      Independent of “Answers per platform”.</p>
    <label class="field">Broader question (parent)<input list="main-keys" data-o="${o}" data-f="parent" data-rerender="view" value="${esc(m.parent || "")}" placeholder="none"></label>
    ${ancestors(m).length ? `<div class="small">Path: ${ancestors(m).reverse().map((k) => `<a href="#/main/${encodeURIComponent(k)}">${esc(k)}</a>`).join(" › ")} › <strong>${esc(m.key)}</strong></div>` : ""}
    ${childrenOf(m.key).length ? `<div class="small">Narrower questions: ${childrenOf(m.key).map((c) => `<a class="chip" href="#/main/${encodeURIComponent(c.key)}" title="${esc(c.text)}">${esc(c.key)}</a>`).join(" ")}</div>` : ""}`;

  const directRows = listed.filter((x) => !x.via);
  const viaKeys = [...new Set(listed.filter((x) => x.via).map((x) => x.via))];
  const usedGroups = viaKeys.length
    ? [...(directRows.length ? [{ id: "used-direct", head: "Mapped directly", rows: directRows }] : []),
      ...viaKeys.map((v) => ({ id: `used-attr-${v}`, head: "As an entry question of",
        link: `<a href="#/main/${encodeURIComponent(v)}"><code>${esc(v)}</code></a>`, rows: listed.filter((x) => x.via === v) }))]
    : [{ id: "", head: "", rows: listed }];
  const groupHead = ({ id, head, link, rows }) => { const open = usedGroupOpen(id); return `<tr class="group"><td colspan="${hasFields ? 9 : 8}">
      <button type="button" class="fold" data-a="used-fold" data-g="${esc(id)}" aria-expanded="${open}"><span class="chev" aria-hidden="true">▸</span> ${head} <span class="muted">(${rows.length})</span></button>
      ${link || ""}</td></tr>`; };
  const usedBody = listed.length ? `<div class="table-wrap"><table><thead><tr><th>Platform</th><th>Key</th><th>Question</th><th>Type</th><th>Required</th><th>Resolution</th><th>Shown if</th><th>Operation / sources</th>${hasFields ? "<th>Per entry</th>" : ""}</tr></thead>
      ${usedGroups.map((g) => `<tbody data-grp="${esc(g.id)}">${g.head ? groupHead(g) : ""}`
        + g.rows.map(({ p, q, via }) => `<tr class="${q.resolution === "mapped" ? "" : "muted"}" ${g.head && !usedGroupOpen(g.id) ? "hidden" : ""}><td>${esc(p.name)}${routeOf(p) !== "art40-12" ? ` <span class="badge warning">Art. 40(4)</span>` : ""} ${relBadge(q)}</td>
        <td><a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(q.key)}</a></td><td>${esc(q.text)}</td>
        <td class="small">${esc(q.type_raw || q.input_type)}</td>
        <td class="small">${q.required === true ? `<span class="badge danger">required</span>` : q.required === false ? "optional" : `<span class="muted">n/a</span>`}</td>
        <td class="small"><span class="res-dot" style="background:${RES_COLORS[q.resolution]}"></span>${esc(RES_LABELS[q.resolution] || q.resolution)}</td>
        <td class="small ${q.conditions.length ? "" : q.condition_raw ? "warn-text" : "muted"}">${esc(condsText(q) || "always")}</td>
        <td>${q.operation ? `<span class="badge warning">${esc(q.operation)}</span> ` : ""}${q.src.length > 1 ? `<span class="small muted">${esc(q.src.join(", "))}</span>` : ""}</td>
        ${hasFields ? via ? `<td class="small muted">—</td>` : `<td class="small ${chosenFields(q, m.key) ? "" : "warn-text"}">${esc(chosenFields(q, m.key) ? chosenFields(q, m.key).map((fk) => fieldLabel(m.key, fk)).join(", ") || "none" : "not chosen")}${q.max_items ? ` · max ${q.max_items}` : ""}</td>` : ""}</tr>`).join("") + "</tbody>").join("")}
    </table></div>` : `<p class="muted">Not used. Map it from a platform question, or delete it.</p>`;

  const ordaBody = `
    <p class="small muted">The path starts at the submitted application (<code>orda:DataAccessApplication</code>) and ends at the answer.
      Steps are joined by <code>/</code>; <code>^</code> walks a property backwards. It is exported as a SHACL property shape.</p>
    ${ordaGraphHtml(m)}
    <label class="field">ORDA path<input class="mono" data-o="${oo}" data-f="path" data-rerender="view" value="${esc(m.orda.path)}" placeholder="orda:madeBy/orda:hasPersonName/cerif-person-name:firstNames"></label>
    ${m.orda.path ? `<details><summary class="small muted">Step details</summary>${pathStepsHtml(m.orda.path)}</details>` : ""}
    <div class="edit-row"><input list="orda-terms" id="orda-step" placeholder="find an ORDA term…" style="flex:1" aria-label="ORDA term to add">
      <button class="btn btn-small" data-a="orda-step" data-o="${oo}">+ step</button>
      <button class="btn btn-small" data-a="orda-step" data-inverse="1" data-o="${oo}" title="Walk the property backwards (^)">+ inverse step</button>
      <button class="btn btn-small btn-ghost" data-a="orda-step-back" data-o="${oo}">remove last step</button></div>
    <div class="grid-2">
      <label class="field">Match (answer vs. path end)<select data-o="${oo}" data-f="match">${S.enums.orda_matches.map((v) => `<option ${m.orda.match === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="field">Term, if there is no path<input list="orda-terms" data-o="${oo}" data-f="term" data-t="nullable" data-rerender="view" value="${esc(m.orda.term || "")}" placeholder="orda:…"></label>
    </div>
    ${term ? termInfoHtml(term) : m.orda.term ? `<div class="warn-text">Term not in the ORDA snapshot.</div>` : ""}
    <label class="field">Missing in ORDA (proposed term or note)<input data-o="${oo}" data-f="proposed" value="${esc(m.orda.proposed)}" placeholder="e.g. region on cerif:Physical_Address"></label>
    ${m.orda.workbook ? `<div class="small muted">Workbook ORDA column: <code>${esc(m.orda.workbook)}</code></div>` : ""}`;

  const helpBody = `<label class="field">Helper line <span class="small muted">(under the field; errors replace it)</span><input data-o="${o}" data-f="help" value="${esc(m.help)}" placeholder="e.g. As registered with your national research authority."></label>
    ${limitCardsRow(m)}
    ${helpSectionBody(m)}
    <p class="small muted">Help for a whole wizard section is edited under <a href="#/flow">Wizard flow</a>${placeOf(m.key) ? `: ${esc(placeOf(m.key).st.label)}` : ""}.</p>`;
  const LL = linkedLimits(m); const st = strictest(m); const conflicts = limitConflicts(m);
  const stParts = Object.entries(st).filter(([, x]) => x).map(([k, x]) => `${esc(RULE_LABELS[k])} ${x.v} <span class="muted">(${esc(x.who)})</span>`);
  const validationBody = `
    <p class="small muted">IDAT's own rule for the answer is checked in the form. The platforms' limits are checked per platform
      (a field message names the platform); they come from each platform question's <em>Limits</em>.</p>
    <div class="edit-row"><span class="lbl">IDAT's rule</span>${rulesEditorHtml(m, "validation", m.input_type, `data-o="${o}"`)}
      ${LL.length ? `<button type="button" class="btn btn-small" data-a="val-strictest" data-o="${o}" title="copy the strictest maxima of the platforms">Use strictest maxima</button>` : ""}</div>
    ${LL.length ? `<div class="table-wrap"><table><thead><tr><th>Platform</th><th>Question</th><th>Limits</th><th></th></tr></thead><tbody>
      ${LL.map(({ p, q, c, shared }) => `<tr><td>${esc(p.name)}</td><td><a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(q.key)}</a> <span class="small muted">${esc(q.text.slice(0, 60))}</span></td>
        <td>${limitChips(c)}${q.constraints_suggested ? ` <span class="badge warning">suggested</span>` : ""}</td>
        <td class="small muted">${shared ? `whole answer composed from ${esc(q.src.join(" + "))}` : ""}</td></tr>`).join("")}
    </tbody></table></div>
    <div class="small"><strong>Strictest:</strong> ${stParts.join(" · ") || "—"}</div>` : `<p class="small muted">No platform question mapped to it records a limit.</p>`}
    ${conflicts.map((c) => `<div class="err-text">${esc(c)}. One answer cannot serve both: split it into a short and a long MAIN question (narrower questions).</div>`).join("")}`;
  const checklistBody = `
    <div class="toolbar">${S.data.checklists?.map((c) => `<a class="small" href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)} v${esc(c.version)} ↗</a>`).join("") || ""}</div>
    <div class="chips">${(m.checklist || []).map((r, i) => `<span class="chip" title="${esc(checklistItem(r)?.label || "unknown item")}">${esc(r)} <span class="muted small">${esc(checklistItem(r)?.label || "?")}</span>
      <button type="button" aria-label="Remove ${esc(r)}" data-a="cl-del" data-i="${i}" data-o="${o}">×</button></span>`).join("") || `<span class="small muted">No checklist items linked.</span>`}</div>
    <div class="edit-row"><select id="cl-add" aria-label="Checklist item"><option value="">add a checklist item…</option>${checklistItems().filter((i) => !(m.checklist || []).includes(i.id)).map((i) => `<option value="${esc(i.id)}">${esc(i.id)} — ${esc(i.label)}</option>`).join("")}</select>
      <button class="btn btn-small" data-a="cl-add" data-o="${o}">Add</button></div>`;

  app().innerHTML = `
    <div class="split">
      <div class="card sidelist pinned"><div class="sidelist-head"><input type="search" placeholder="Filter" value="${esc(S.f.mSearch)}" data-filter="mSearch" style="width:100%" aria-label="Filter MAIN questions"></div>
        <div id="main-side" class="sidelist-body" data-keep-scroll="side">${side}</div>
        <div class="sidelist-foot"><button class="btn" style="width:100%" data-a="main-new">New MAIN question</button></div></div>
      <section class="edit" style="gap:var(--sp-md)">
        <div class="toolbar"><h1 class="grow"><code style="font-size:20px">${esc(m.key)}</code></h1>${itemCrumb(m)}
          ${KEY_RE.test(m.key) ? "" : `<span class="badge danger">key is not a valid identifier</span>`}
          <button class="btn" data-a="main-rename" data-o="${o}">Rename key</button>
          <button class="btn btn-danger" data-a="main-delete" data-o="${o}" ${uses.length ? `disabled title="Used by ${uses.length} platform questions"` : ""}>Delete</button></div>
        ${section("question", "Question", "", questionBody)}
        <div class="row-2">
          ${section("granularity", "Granularity", m.parent_suggested && m.parent ? `<span class="badge warning">suggested parent</span><button class="btn btn-small" data-a="accept-flag" data-flag="parent_suggested" data-o="${o}">Accept</button>` : "", granBody)}
          ${itemFieldsCard(m, o, uses)}
        </div>
        ${isList(m) ? listCardSection(m, o) + listMatrixSection(m) : ""}
        ${section("help", `Help${(m.tips || []).length + (m.cards || []).length ? ` <span class="small muted">(${(m.tips || []).length} tips, ${(m.cards || []).length} cards)</span>` : ""}`,
          [...(m.tips || []), ...(m.cards || [])].some(isSuggested) ? `<span class="badge warning">suggestions</span>` : "", helpBody)}
        ${section("validation", `Validation${LL.length ? ` <span class="small muted">(${LL.length} platform limits)</span>` : ""}`,
          conflicts.length ? `<span class="badge danger">conflict</span>` : "", validationBody)}
        ${section("used", usedTitle(uses),
          listed.length > uses.length ? `<span class="small muted">${listed.length - uses.length} more list it but are not mapped</span>` : "", usedBody)}
        ${section("orda", "ORDA alignment", `${m.orda.suggested ? `<span class="badge warning">suggestion — not reviewed</span><button class="btn btn-small" data-a="orda-accept" data-o="${oo}">Accept</button>` : ""}
          <span class="small muted">${esc(S.ordaVersion || "no ORDA snapshot — run tools/fetch_orda.py")}</span>`, ordaBody)}
        ${(S.data.checklists || []).length ? section("checklist", "Art. 40(4) checklist",
          m.checklist_suggested && (m.checklist || []).length ? `<span class="badge warning">suggested links</span><button class="btn btn-small" data-a="accept-flag" data-flag="checklist_suggested" data-o="${o}">Accept</button>` : "", checklistBody) : ""}
      </section>
    </div>`;
}

/* ---------- ORDA path as nodes ---------- */
const namedClass = (list) => (list || []).find((c) => c && !c.startsWith("(")) || "";
// Steps after the last one that lands on a researcher: the part of an applicant question's path that
// also applies to each item of a list question (e.g. hasPersonName/firstNames for each collaborator).
function researcherTail(path) {
  const steps = parsePath(path); let cut = -1;
  steps.forEach((st, i) => { const t = ordaTerm(st.curie); if (t && /Researcher$/.test(namedClass(st.inverse ? t.domain : t.range))) cut = i; });
  return steps.slice(cut + 1).map((st) => (st.inverse ? "^" : "") + st.curie).join("/");
}
// The part of an attribute's MAIN question path that applies to each item: after the list question's own
// path (narrower questions, e.g. funding-country under funding-sources), else after the applicant (collaborators).
function attributeTail(m, path) {
  const own = (m.orda?.path || "").trim();
  if (own && path.startsWith(`${own}/`)) return path.slice(own.length + 1);
  return researcherTail(path);
}
function ordaGraphHtml(m) {
  const steps = parsePath(m.orda?.path);
  if (!steps.length) return "";
  const nodes = [{ cls: "orda:DataAccessApplication", attrs: [] }]; const edges = [];
  steps.forEach((st, i) => {
    const t = ordaTerm(st.curie); const last = i === steps.length - 1; const problem = stepProblem(st);
    if (t && t.kind === "datatype-property" && !st.inverse) {
      nodes[nodes.length - 1].attrs.push({ curie: st.curie, type: namedClass(t.range), answer: last, problem });
      return;
    }
    edges.push({ ...st, problem });
    nodes.push({ cls: t ? namedClass(st.inverse ? t.domain : t.range) : "", attrs: [], answer: last });
  });
  const end = nodes[nodes.length - 1];
  if (itemFields(m.key).length) {
    // a list question: each item carries its attributes; "like" questions lend their ORDA path
    end.items = itemFields(m.key).map((f) => ({ label: f.label || f.key, tail: f.like ? attributeTail(m, mainByKey(f.like)?.orda?.path || "") : "", like: f.like }));
  }
  const nodeHtml = (n) => {
    const t = n.cls ? ordaTerm(n.cls) : null;
    return `<div class="onode ${n.answer ? "answer" : ""}">
      <div class="onode-h"><code>${esc(n.cls || "?")}</code>${t?.label ? `<span class="small muted">${esc(t.label)}</span>` : ""}
        ${n.answer ? `<span class="badge info">answer${n.items ? " · one per entry" : ""}</span>` : ""}</div>
      ${n.attrs.length || n.items ? `<ul>${n.attrs.map((a) => `<li class="${a.answer ? "answer" : ""}"><code>${esc(a.curie)}</code>${a.type ? ` <span class="muted">: ${esc(a.type)}</span>` : ""}
          ${a.answer ? `<span class="badge info">answer</span>` : ""}${a.problem ? ` <span class="err-text">${esc(a.problem)}</span>` : ""}</li>`).join("")}
        ${(n.items || []).map((x) => `<li><strong>${esc(x.label)}</strong> ${x.tail ? `<code class="small">${esc(x.tail)}</code>` : `<span class="small muted">${x.like ? `no ORDA path on ${esc(x.like)}` : "no ORDA path"}</span>`}</li>`).join("")}</ul>` : ""}
    </div>`;
  };
  return `<div class="ograph" aria-label="ORDA path as nodes">${nodes.map((n, i) => (i ? `<div class="oedge ${edges[i - 1].problem ? "err-text" : ""}" title="${esc(ordaTerm(edges[i - 1].curie)?.label || edges[i - 1].problem || "")}">
      <code>${esc(edges[i - 1].curie)}</code><span aria-hidden="true">${edges[i - 1].inverse ? "←" : "→"}</span>${edges[i - 1].inverse ? `<span class="small muted">inverse</span>` : ""}</div>` : "") + nodeHtml(n)).join("")}</div>`;
}

// Count badges for a MAIN question: direct uses, plus a dashed one for uses as an attribute per item.
// What counts: platform questions (sidebar) or platforms (matrix "#").
function useBadges(uses, count = (l) => l.length, noun = "platform question") {
  const direct = uses.filter((x) => !x.via); const attr = uses.filter((x) => x.via);
  const d = count(direct); const a = count(attr);
  const vias = [...new Set(attr.map((x) => x.via))].join(", ");
  return `<span class="badge ${d || a ? "" : "danger"}" title="${d} ${noun}${d === 1 ? "" : "s"} mapped directly">${d}</span>`
    + (a ? ` <span class="badge attr" title="${a} ${noun}${a === 1 ? "" : "s"} as an entry question of ${esc(vias)}">+${a}</span>` : "");
}

// "Used by 5 platform questions on 3 platforms: 3 direct (2 platforms) · 2 as an attribute of collab-list (2 platforms)"
function usedTitle(uses) {
  const n = (k, one, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;
  const platforms = (list) => new Set(list.map((x) => x.p.slug)).size;
  const direct = uses.filter((x) => !x.via); const attr = uses.filter((x) => x.via);
  const title = `Used by ${n(uses.length, "platform question")} on ${n(platforms(uses), "platform")}`;
  if (!attr.length) return title;
  const vias = [...new Set(attr.map((x) => x.via))].map(esc).join(", ");
  return `${title} <span class="small muted">: ${direct.length} direct (${n(platforms(direct), "platform")})
    · ${attr.length} as an attribute of ${vias} (${n(platforms(attr), "platform")})</span>`;
}

// The platform questions that take something from a list: through q.list (pick items), or mapped
// directly to one of its items (all entries combined).
function listUses(m) {
  const items = listItems(m);
  return shownPlatforms().flatMap((p) => p.questions.filter((q) => q.resolution === "mapped").map((q) => ({ p, q })))
    .filter(({ q }) => listQ(q, m.key) || (!q.list && q.src.some((k) => items.includes(k))));
}
const neededBy = (m, k) => listUses(m).filter(({ q }) => (listQ(q, m.key) ? (q.list.items || []).includes(k) : q.src.includes(k)));
// "collab-list › collab-email · 4 of 7 ← →" under an item's key
function itemCrumb(m) {
  const lst = listOf(m.key); if (!lst) return "";
  const it = listItems(lst); const i = it.indexOf(m.key);
  const nav = (j, label) => (j >= 0 && j < it.length ? `<a class="btn btn-small btn-ghost" href="#/main/${encodeURIComponent(it[j])}" title="${esc(it[j])}" aria-label="${label} entry question">${label === "previous" ? "←" : "→"}</a>` : "");
  return `<span class="crumb small"><a href="#/main/${encodeURIComponent(lst.key)}">${esc(lst.key)}</a> › ${esc(m.key)} · entry question ${i + 1} of ${it.length} ${nav(i - 1, "previous")}${nav(i + 1, "next")}</span>`;
}
// Beside Granularity: an item's place in its list (who needs it, what fills it); a list points to its card below
function itemFieldsCard(m, o, uses) {
  const lst = listOf(m.key);
  if (lst) {
    const by = neededBy(lst, m.key);
    return section("attributes", "Entry question of a list", "", `<p class="small">Asked once per entry of <a href="#/main/${encodeURIComponent(lst.key)}">${esc(lst.key)}</a>
      (${esc(lst.text)}), in its card, not on a page of its own. A “show only when” rule on another entry question of the same list applies within the entry.</p>
      <div class="edit-row"><span class="lbl">Needed by</span><span class="small ${by.length ? "" : "muted"}">${by.length ? by.map(({ p, q }) =>
        `<a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(p.name)} ${esc(q.key)}</a>${listQ(q, lst.key) ? "" : " (direct)"}`).join(", ") : "no platform question"}</span></div>
      <div class="edit-row"><span class="lbl" title="the question about the applicant this entry question mirrors">Like</span>
        <input list="main-keys" size="20" data-o="${o}" data-f="like" data-rerender="view" value="${esc(m.like || "")}" placeholder="e.g. email-inst" aria-label="Like">
        ${m.like ? chainHtml(m.key) : ""}</div>
      ${lst.link_people ? `<p class="small muted">For a linked idat user, this entry question is filled the way its like question is prefilled for the applicant.</p>` : ""}`);
  }
  if (isList(m)) return section("attributes", "List", "", `<p class="small">Answered with one entry per ${esc(m.card?.noun || "entry")}:
    the Item Block and who needs which entry question are below.</p>`);
  return section("attributes", "List", "", `<p class="small muted">Make this a list when its answer has one entry per collaborator, funding source …:
    add the first item question, and the question becomes a list with a card. Several parts of <em>one</em> answer are narrower questions instead (Granularity).</p>
    <div class="edit-row"><span class="suggest-wrap"><input placeholder="+ entry question: search MAIN questions or type the text of a new one" size="44" autocomplete="off"
      role="combobox" aria-autocomplete="list" aria-expanded="false" data-a-input="fld-search" data-o="${o}" aria-label="Add entry question"></span></div>`);
}
// The card of a list, laid out like a wizard page: texts, entries allowed, items in order with their width
function listCardSection(m, o) {
  const card = m.card || (m.card = newCard(m)); const co = reg(card); const qs = card.questions;
  const rows = qs.map((e, i) => { const x = mainByKey(e.key); return `<li class="order-row"><span class="order-n">${i + 1}</span>
      <button type="button" class="btn btn-small btn-ghost" data-a="it-move" data-i="${i}" data-dir="-1" data-o="${o}" ${i ? "" : "disabled"} aria-label="Move ${esc(e.key)} up">↑</button>
      <button type="button" class="btn btn-small btn-ghost" data-a="it-move" data-i="${i}" data-dir="1" data-o="${o}" ${i < qs.length - 1 ? "" : "disabled"} aria-label="Move ${esc(e.key)} down">↓</button>
      <a class="chip ${x ? "" : "unknown"}" href="#/main/${encodeURIComponent(e.key)}">${esc(e.key)}</a><span class="badge">${esc(x?.input_type || "?")}</span>
      ${x && ruleOf(x) ? `<span class="badge" title="asked only while ${esc(ruleText(x))}">when ${esc(condsOf(x).map((c) => c.question).join(" & "))}</span>` : ""}
      ${m.link_by === e.key ? `<span class="badge info" title="its answer finds a registered idat user">finds account</span>` : ""}
      <span class="grow small order-text">${esc(x ? x.text : "")}</span>
      ${m.link_people ? chainHtml(e.key) : ""}
      <select class="small" data-a-input="card-width" data-o="${o}" data-k="${esc(e.key)}" aria-label="Width of ${esc(e.key)}">${Object.entries(WIDTHS).map(([w, v]) =>
        `<option value="${w}" ${(e.width || "full") === w ? "selected" : ""}>${v.label}</option>`).join("")}</select>
      <button type="button" class="btn btn-small btn-ghost" data-a="it-del" data-i="${i}" data-o="${o}" aria-label="Remove ${esc(e.key)} from the card">×</button></li>`; }).join("");
  const nf = card.name_from || []; const noun = card.noun || "entry";
  // preview as in Figma 03.7: numbered folds headed by the entry's name, the second one open with its grid
  const name = nf.length ? nf.map((k) => `‹${k}›`).join(" ") : "";
  // Figma Form / Item Row: Status Complete (✓), Incomplete ("n of m answered"), Error ("n to fix")
  const fold = (n, open, status) => `<div class="entry-fold ${open ? "open" : ""}"><span class="entry-n">${n}</span><span class="grow">${esc(name || `${noun} ${n}`)}</span>
    <span class="small muted">${status}</span><span class="small muted">${open ? "▴" : "▾"}</span></div>`;
  // limit hint as in Figma Form / Item Block: the lowest platform maximum names its platform
  const low = listUses(m).filter(({ q }) => listQ(q, m.key)?.max).map(({ p, q }) => ({ p, max: q.list.max })).sort((a, b) => a.max - b.max)[0];
  const caps = [card.max, low?.max].filter(Boolean); const max = caps.length ? Math.min(...caps) : null;
  const hint = max ? `2 of ${max} ${noun}s${low ? ` · ${low.p.name} accepts at most ${low.max}` : ""}.` : `2 ${noun}s, no maximum.`;
  const grid = qs.length ? `<div class="card-preview" aria-label="Preview of the entries">${fold(1, false, "✓ Complete")}${fold(2, true, `${Math.max(qs.length - 1, 0)} of ${qs.length} answered`)}<div class="entry-body"><div class="page-grid">${qs.map((e) =>
    `<span class="page-cell" style="grid-column: span ${WIDTHS[e.width || "full"]?.cols || 6}" title="${esc(mainByKey(e.key)?.text || "")}">${m.link_by === e.key ? "⌕ " : ""}${esc(e.key)}</span>`).join("")}</div>
    <div class="small entry-remove" title="with only one entry: “Clear this ${esc(noun)}” (Figma Items=One)">× Remove this ${esc(noun)}</div></div>
    <div class="entry-foot"><span class="entry-add">+ ${esc(card.add_label || `Add ${noun}`)}</span><span class="small muted">${esc(hint)}</span></div></div>` : "";
  const cnt = (f, lbl) => `<label class="small">${lbl} <input type="number" min="${f === "min" ? 0 : 1}" style="width:64px" value="${esc(card[f] ?? "")}" placeholder="${f === "min" ? "0" : "any"}"
      data-a-input="list-count" data-o="${co}" data-f="${f}" aria-label="${lbl} entries"></label>`;
  const nameRow = `<div class="edit-row"><span class="lbl" title="the answers of these entry questions, joined, head each entry (Figma 03.7: “2 Jonas Berg”)">Entry name</span><span class="chips">
    ${qs.map((e) => `<button type="button" class="btn btn-small toggle" aria-pressed="${nf.includes(e.key)}" data-a="card-name" data-o="${o}" data-k="${esc(e.key)}">${esc(e.key)}</button>`).join("")}
    ${nf.length ? "" : `<span class="small warn-text">none: entries are headed by their number only</span>`}</span></div>`;
  return section("card", `Item Block <span class="small muted">(${qs.length} entry questions, asked once per entry; Figma: Form / Item Block)</span>`, "", `
    ${nameRow}
    <div class="edit-row"><label class="field" style="flex:2">One entry is a … <span class="small muted">(“3 of 9 researchers”, “Remove this researcher”)</span>
        <input data-o="${co}" data-f="noun" data-rerender="view" value="${esc(card.noun || "")}" placeholder="researcher"></label>
      <label class="field" style="flex:2">Button<input data-o="${co}" data-f="add_label" data-rerender="view" value="${esc(card.add_label || "")}" placeholder="Add researcher"></label>
      ${cnt("min", "Min entries")} ${cnt("max", "Max entries")}</div>
    <label class="field">Description <span class="small muted">(optional, under the list's heading, e.g. “One entry per researcher. Open one to edit it.”)</span><input data-o="${co}" data-f="description" value="${esc(card.description || "")}"></label>
    <label class="check"><input type="checkbox" data-o="${o}" data-f="link_people" data-rerender="view" ${m.link_people ? "checked" : ""}>
      Entries can be linked idat users <span class="small muted">(their entry questions are filled from the linked account: see each one's like chain)</span></label>
    ${m.link_people ? `<div class="edit-row"><label class="field">Find registered researchers by <span class="small muted">(the entry question whose answer looks up an idat account; ask it first)</span>
      <select data-o="${o}" data-f="link_by" data-t="nullable" data-rerender="view"><option value="">nothing: always typed in</option>${qs.map((e) =>
        `<option value="${esc(e.key)}" ${m.link_by === e.key ? "selected" : ""}>${esc(e.key)}</option>`).join("")}</select></label>
      ${m.link_by && qs[0]?.key !== m.link_by ? `<span class="badge warning" title="the lookup should come first, so the other answers can be filled from the account">not asked first</span>` : ""}</div>` : ""}
    ${rows ? `<ol class="order-list">${rows}</ol>${grid}` : `<p class="small muted">No entry questions yet.</p>`}
    <div class="edit-row"><span class="suggest-wrap"><input placeholder="+ entry question: search MAIN questions or type the text of a new one" size="44" autocomplete="off"
      role="combobox" aria-autocomplete="list" aria-expanded="false" data-a-input="fld-search" data-o="${o}" aria-label="Add entry question"></span>
      <span class="small muted">Enter adds it</span></div>`);
}
// Items × platform questions: which question needs which item; click a cell to change it
function listMatrixSection(m) {
  const uses = listUses(m); const items = listItems(m);
  if (!uses.length) return section("list-matrix", "Who needs which entry question", "", `<p class="small muted">No platform question is mapped to ${esc(m.key)} or its entry questions.</p>`);
  const head = uses.map(({ p, q }) => { const l = listQ(q, m.key);
    return `<th class="small" title="${esc(q.text)}"><a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(p.name)}<br>${esc(q.key)}</a><br>
      ${l ? `<span class="muted">${l.mode === "per-item" ? "per entry" : "joined"}${l.max ? ` · ≤${l.max}` : ""}</span>${l.items === null ? `<br><span class="badge warning">not decided</span>` : ""}${l.suggested ? `<br><span class="badge warning">suggested</span>` : ""}`
        : `<span class="muted" title="mapped to the entry questions directly: the answers of all entries combined">direct</span>`}</th>`; }).join("");
  const body = items.map((k) => { const by = neededBy(m, k).length;
    return `<tr><th class="small"><a href="#/main/${encodeURIComponent(k)}">${esc(k)}</a></th>${uses.map(({ q }) => {
      const l = listQ(q, m.key);
      if (!l) return `<td class="mx-cell">${q.src.includes(k) ? "●" : ""}</td>`;
      const on = (l.items || []).includes(k);
      return `<td class="mx-cell"><button type="button" class="mx-toggle" aria-pressed="${on}" data-a="fld-toggle" data-o="${reg(q)}" data-k="${esc(m.key)}" data-fk="${esc(k)}"
        aria-label="${esc(q.key)} needs ${esc(k)}">${on ? "✓" : ""}</button></td>`; }).join("")}
      <td class="small ${by ? "" : "warn-text"}">${by}</td></tr>`; }).join("");
  return section("list-matrix", `Who needs which entry question <span class="small muted">(${uses.length} platform questions)</span>`, "", `
    <p class="small muted">✓ the question takes this answer from each entry (click to change); ● mapped to the entry question directly. “not decided”: none picked yet.</p>
    <div class="table-wrap"><table class="ops list-matrix"><thead><tr><th></th>${head}<th class="small">needed by</th></tr></thead><tbody>${body}</tbody></table></div>`);
}

/* ---------- Operations ---------- */
const opByKey = (k) => ops().find((o) => o.key === k);
// Operations offered for a platform: general ones (no platforms) plus those assigned to it.
const opAllowed = (o, p) => !(o.platforms || []).length || o.platforms.includes(p.slug);
// Name of the operation input that MAIN source number i fills (the last input repeats if it takes several values).
function opInputLabel(op, i) {
  const inp = op?.inputs || [];
  if (!inp.length) return "";
  if (i < inp.length) return inp[i].label || inp[i].key;
  return inp[inp.length - 1].many ? (inp[inp.length - 1].label || inp[inp.length - 1].key) : "";
}
// "" if the number of MAIN sources fits the operation's inputs, else what it expects.
function opArityProblem(op, n) {
  const inp = op?.inputs || [];
  if (!inp.length) return "";
  const many = inp[inp.length - 1].many;
  const min = many ? inp.length - 1 : inp.length;
  if (n < Math.max(min, 1) || (!many && n > inp.length)) return `expects ${many ? `at least ${Math.max(min, 1)}` : inp.length} input${inp.length === 1 && !many ? "" : "s"}: ${inp.map((x) => x.key + (x.many ? "…" : "")).join(", ")}`;
  return "";
}
function renderOperations() {
  const u = opUsage();
  const usedOn = (key) => [...new Set(platforms().flatMap((p) => p.questions.filter((q) => q.resolution === "mapped" && q.operation === key).map(() => p.name)))];
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Operations</h1><button class="btn" data-a="op-new">New operation</button></div>
    <p class="small muted">An operation combines or converts MAIN answers into one platform answer. Its <strong>inputs</strong> are filled
      by the platform question's MAIN sources in order; an input marked <em>several</em> takes all remaining sources. An operation
      assigned to <strong>platforms</strong> is offered only on those; without platforms it is general. “Implemented” is read from
      <code>idat/dsa40_form_handler/validation/operator.py</code> (<code>hydrate_operator</code>).</p>
    <div class="card"><table class="ops"><thead><tr><th>Key</th><th>Description</th><th>Inputs</th><th>Platforms</th><th>idat</th><th>Used</th><th></th></tr></thead><tbody>
      ${ops().map((x) => { const o = reg(x); const on = usedOn(x.key); const off = on.filter((n) => (x.platforms || []).length && !x.platforms.some((sl) => platformBySlug(sl)?.name === n));
        return `<tr><td><code>${esc(x.key)}</code><br><button class="btn btn-small btn-ghost" data-a="op-rename" data-o="${o}">rename</button>
          ${(x.aliases || []).length ? `<div class="small muted" title="old keys, mapped to this one on a workbook re-import">was ${esc(x.aliases.join(", "))}</div>` : ""}</td>
        <td><textarea rows="2" style="width:100%" data-o="${o}" data-f="description" aria-label="Description of ${esc(x.key)}">${esc(x.description)}</textarea></td>
        <td><div class="chips">${(x.inputs || []).map((inp, i) => { const io = reg(inp); return `<span class="chip">
            <input class="bare" size="${Math.max(4, inp.key.length)}" data-o="${io}" data-f="key" value="${esc(inp.key)}" aria-label="Input ${i + 1} of ${esc(x.key)}">
            ${i === x.inputs.length - 1 ? `<label class="small muted" title="takes all remaining MAIN sources"><input type="checkbox" data-o="${io}" data-f="many" ${inp.many ? "checked" : ""}> several</label>` : ""}
            <button type="button" aria-label="Remove input ${esc(inp.key)}" data-a="op-in-del" data-i="${i}" data-o="${o}">×</button></span>`; }).join("")}
          <button class="btn btn-small" data-a="op-in-add" data-o="${o}">+ input</button></div></td>
        <td><div class="chips">${(x.platforms || []).map((sl, i) => `<span class="chip ${platformBySlug(sl) ? "" : "unknown"}">${esc(platformBySlug(sl)?.name || sl)}
            <button type="button" aria-label="Remove ${esc(sl)}" data-a="op-pl-del" data-i="${i}" data-o="${o}">×</button></span>`).join("") || `<span class="small muted">all (general)</span>`}
          <select data-a-input="op-pl-add" data-o="${o}" aria-label="Assign ${esc(x.key)} to a platform"><option value="">+ platform…</option>
            ${platforms().filter((p) => !(x.platforms || []).includes(p.slug)).map((p) => `<option value="${esc(p.slug)}">${esc(p.name)}</option>`).join("")}</select></div>
          ${off.length ? `<div class="warn-text small">also used on ${esc(off.join(", "))}</div>` : ""}</td>
        <td>${isImplemented(x.key) ? `<span class="badge success">implemented</span>` : `<span class="badge warning">missing</span>`}</td>
        <td title="${esc(on.join(", "))}">${u.get(x.key) || 0}</td>
        <td><button class="btn btn-small btn-danger" data-a="op-delete" data-o="${o}" ${u.get(x.key) ? "disabled" : ""}>Delete</button></td></tr>`; }).join("")}
    </tbody></table>
    <div class="card-body"><div><button class="btn" data-a="op-new">New operation</button></div></div></div>`;
}

/* ---------- Groups (the editor's grouping of questions; "categories" in the file) ---------- */
function renderCategories() {
  const cats = S.data.categories;
  const nQ = (k) => shownPlatforms().reduce((n, p) => n + p.questions.filter((q) => q.category === k).length, 0);
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Groups</h1><button class="btn" data-a="grp-add">New group</button></div>
    <p class="small muted">Drag a group by ⠿ in its heading to reorder the groups. Groups sort the questions in this editor (lists, sidebars, the platform view) and become the question's category in idat.
      Every MAIN question and platform question belongs to one: pick it on the question. Where idat asks a question is set separately, in the
      <a href="#/flow">Wizard flow</a>. <strong>Old keys</strong> are the category values a group replaces; workbook re-imports and idat's data
      migration map them to the group. Merging keeps them; delete is only possible for an empty group without old keys.</p>
    ${cats.map((c, i) => {
      const o = reg(c); const id = `grp-${c.key}`; const members = groupMembers(c.key); const used = members.length + nQ(c.key);
      return `<details class="card section" data-open-section="${id}" data-drop-group-card="${esc(c.key)}" ${S.opened.has(id) ? "open" : ""}>
        <summary draggable="true" data-drag-group="${esc(c.key)}"><span class="drag-handle" title="Drag to reorder the groups" aria-hidden="true">⠿</span><h2 class="grow">${esc(c.label)} <code class="small muted">${esc(c.key)}</code>
          <span class="small muted">${members.length} MAIN · ${nQ(c.key)} platform questions</span></h2>
          ${i > 0 ? `<button type="button" class="btn btn-small btn-ghost" data-a="grp-move" data-i="${i}" data-dir="-1" aria-label="Move ${esc(c.label)} up">↑</button>` : ""}
          ${i < cats.length - 1 ? `<button type="button" class="btn btn-small btn-ghost" data-a="grp-move" data-i="${i}" data-dir="1" aria-label="Move ${esc(c.label)} down">↓</button>` : ""}
          <button type="button" class="btn btn-small" data-a="grp-rename" data-o="${o}">Rename key</button>
          <button type="button" class="btn btn-small" data-a="grp-merge" data-o="${o}">Merge into…</button>
          <button type="button" class="btn btn-small btn-danger" data-a="grp-delete" data-o="${o}" ${used || (c.legacy || []).length ? `disabled title="${used ? "still has questions" : "has old keys: merge it instead"}"` : ""}>Delete</button></summary>
        <div class="card-body">
          <label class="field">Label<input data-o="${o}" data-f="label" value="${esc(c.label)}"></label>
          <label class="field">Description <span class="small muted">(what belongs in this group; shown as a hint in the editor)</span><textarea rows="2" data-o="${o}" data-f="description">${esc(c.description || "")}</textarea></label>
          <div class="small">Old keys: ${(c.legacy || []).map((k) => `<code>${esc(k)}</code>`).join(", ") || `<span class="muted">none (new group)</span>`}</div>
          <h3>MAIN questions <span class="small muted">drag ⠿ to reorder, or onto another group to move it there</span></h3>
          <div class="order-block" data-drop-group="${esc(c.key)}"><ol class="order-list">${members.map((m) => { const at = placeOf(m.key);
            return `<li class="order-row" draggable="true" data-drag-k="${esc(m.key)}"><span class="drag-handle" title="Drag to move" aria-hidden="true">⠿</span><a class="chip" href="#/main/${encodeURIComponent(m.key)}">${esc(m.key)}</a>${prefillBadge(m)}<span class="grow small order-text">${esc(m.text)}</span>
              ${at ? `<a class="badge" href="#/flow" title="where idat asks it">${esc(placeText(at))}</a>` : `<span class="badge warning" title="idat does not ask it">not in the wizard</span>`}
              <select class="small" data-a-input="grp-q-group" data-k="${esc(m.key)}" aria-label="Group of ${esc(m.key)}">${cats.map((x) =>
                `<option value="${esc(x.key)}" ${x.key === c.key ? "selected" : ""}>${x.key === c.key ? "in this group" : `move to ${esc(x.label)}`}</option>`).join("")}</select></li>`; }).join("")}</ol>${members.length ? "" : `<p class="small muted">none: drop a question here</p>`}</div>
          <div class="edit-row"><input list="main-keys" size="34" placeholder="+ add MAIN question (moves it here)…" data-a-input="grp-q-add" data-key="${esc(c.key)}" aria-label="Add a MAIN question to ${esc(c.label)}"></div>
        </div></details>`;
    }).join("")}`;
}

/* ---------- Wizard flow: the sections of the wizard's “Enter details” step (sidebar), their pages and questions ---------- */
function renderFlow() {
  const steps = flowSteps();
  const off = mains().filter((m) => !placeOf(m.key) && !listOf(m.key)); // items are asked in their list's block
  const stepSel = (k, label) => `<select class="small" data-a-input="fl-q-step" data-k="${esc(k)}" aria-label="${esc(label)}"><option value="">add to section…</option>${steps.map((x) =>
    `<option value="${esc(x.key)}">${esc(x.label || x.key)}</option>`).join("")}</select>`;
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Wizard flow</h1><button class="btn" data-a="fl-add">New section</button></div>
    <p class="small muted">The sections of the wizard's “Enter your details” step, in order: each section is an entry in the wizard sidebar with an icon,
      a description under its heading and help for the whole section. A section has one or more pages; with several, they are listed under it in the
      sidebar by title (also the breadcrumb and the Back button), each with a heading and a description. A page lists MAIN questions from any group,
      in order, with their width on the page grid. Pages and sections that have no questions for the selected platforms are skipped. Groups only sort questions in this editor (<a href="#/categories">Groups</a>). A question is on at most one page; one that is on
      none is not asked.</p>
    ${off.length ? `<div class="card section"><div class="card-body"><h2>Not in the wizard <span class="small muted">${off.length}: idat does not ask them; drag one onto a page or pick a section</span></h2>
      <ol class="order-list">${off.map((m) => `<li class="order-row" draggable="true" data-drag-k="${esc(m.key)}"><span class="drag-handle" title="Drag onto a page" aria-hidden="true">⠿</span><a class="chip" href="#/main/${encodeURIComponent(m.key)}">${esc(m.key)}</a>
        <span class="badge">${esc(CAT_LABELS[m.category] || m.category)}</span><span class="grow small order-text">${esc(m.text)}</span>${stepSel(m.key, `Add ${m.key} to a section`)}</li>`).join("")}</ol></div></div>` : ""}
    ${steps.map((st, i) => {
      const o = reg(st); const id = `fl-${st.key}`; const n = st.pages.reduce((a, pg) => a + pg.questions.length, 0);
      return `<details class="card section" data-open-section="${id}" ${S.opened.has(id) ? "open" : ""}>
        <summary>${icon(st.icon, "icon-lg")}<h2 class="grow"><span class="muted">${i + 1}.</span> ${esc(st.label)} <code class="small muted">${esc(st.key)}</code>
          <span class="small muted">${n} questions · ${st.pages.length} page${st.pages.length > 1 ? "s" : ""}${(st.tips || []).length + (st.cards || []).length ? ` · ${(st.tips || []).length} tips, ${(st.cards || []).length} cards` : ""}</span></h2>
          ${[...(st.tips || []), ...(st.cards || [])].some(isSuggested) ? `<span class="badge warning">suggestions</span>` : ""}
          ${i > 0 ? `<button type="button" class="btn btn-small btn-ghost" data-a="fl-move" data-i="${i}" data-dir="-1" aria-label="Move ${esc(st.label)} up">↑</button>` : ""}
          ${i < steps.length - 1 ? `<button type="button" class="btn btn-small btn-ghost" data-a="fl-move" data-i="${i}" data-dir="1" aria-label="Move ${esc(st.label)} down">↓</button>` : ""}
          <button type="button" class="btn btn-small" data-a="fl-rename" data-o="${o}">Rename key</button>
          <button type="button" class="btn btn-small btn-danger" data-a="fl-delete" data-o="${o}">Delete</button></summary>
        <div class="card-body">
          <div class="grid-2">
            <label class="field">Label <span class="small muted">(sidebar and heading)</span><input data-o="${o}" data-f="label" value="${esc(st.label || "")}"></label>
            <label class="field">Icon <span class="small muted">(idat/assets/icons/allowlist.json)</span><input list="icon-names" data-o="${o}" data-f="icon" data-rerender="view" value="${esc(st.icon || "")}"></label>
          </div>
          <label class="field">Description <span class="small muted">(under the section heading)</span><textarea rows="2" data-o="${o}" data-f="description">${esc(st.description || "")}</textarea></label>
          ${flowPagesHtml(st)}
          <h3>Help for the whole section</h3>${helpSectionBody(st)}
        </div></details>`;
    }).join("")}`;
}

// A section's pages with their questions in wizard order: reorder (↑ ↓ also cross pages), start a new page before a
// question, join a page with the one before, set a question's width, move it to another section or out of the wizard.
function flowPagesHtml(st) {
  const key = esc(st.key); const total = st.pages.reduce((a, pg) => a + pg.questions.length, 0);
  const stepSel = (e) => `<select class="small" data-a-input="fl-q-step" data-k="${esc(e.key)}" aria-label="Section of ${esc(e.key)}">${flowSteps().map((x) =>
    `<option value="${esc(x.key)}" ${x === st ? "selected" : ""}>${x === st ? "in this section" : `move to ${esc(x.label || x.key)}`}</option>`).join("")}<option value="">take out of the wizard</option></select>`;
  let n = 0;
  const body = st.pages.map((pg, pi) => {
    const rows = pg.questions.map((e, j) => {
      const m = mainByKey(e.key); const k = n++; const first = k === 0; const last = k === total - 1;
      return `<li class="order-row" draggable="true" data-drag-k="${esc(e.key)}"><span class="drag-handle" title="Drag to move" aria-hidden="true">⠿</span><span class="order-n">${k + 1}</span>
        <button type="button" class="btn btn-small btn-ghost" data-a="fl-q-move" data-k="${esc(e.key)}" data-dir="-1" ${first ? "disabled" : ""} aria-label="Move ${esc(e.key)} up">↑</button>
        <button type="button" class="btn btn-small btn-ghost" data-a="fl-q-move" data-k="${esc(e.key)}" data-dir="1" ${last ? "disabled" : ""} aria-label="Move ${esc(e.key)} down">↓</button>
        <a class="chip ${m ? "" : "unknown"}" href="#/main/${encodeURIComponent(e.key)}">${esc(e.key)}</a>${m ? prefillBadge(m) : ""}${m && ruleOf(m) ? `<span class="badge${m.show_when_suggested ? " warning" : ""}" title="asked only while ${esc(ruleText(m))}">when ${esc(condsOf(m).map((c) => c.question).join(matchOf(m) === "any" ? " | " : " & "))}</span>` : ""}
        ${m && m.granularity === "platform-specific" ? `<span class="badge info" title="the researcher can give a separate answer for each selected platform (Figma 03.6)">per platform</span>` : ""}
        ${m && isList(m) ? `<a class="badge info" href="#/main/${encodeURIComponent(m.key)}" title="one fold per ${esc(m.card?.noun || "entry")}, “${esc(m.card?.add_label || "Add entry")}”: ${esc(listItems(m).join(", "))}">list: ${listItems(m).length} items per ${esc(m.card?.noun || "entry")}</a>` : ""}
        ${m ? `<span class="badge" title="group">${esc(CAT_LABELS[m.category] || m.category)}</span>` : `<span class="badge danger">unknown MAIN question</span>`}<span class="grow small order-text">${esc(m ? m.text : "")}</span>
        ${j > 0 ? `<button type="button" class="btn btn-small btn-ghost" data-a="fl-break" data-k="${esc(e.key)}" title="Start a new page with this question">New page from here</button>` : ""}
        <select class="small" data-a-input="fl-q-width" data-k="${esc(e.key)}" aria-label="Width of ${esc(e.key)}">${Object.entries(WIDTHS).map(([w, x]) =>
          `<option value="${w}" ${widthOf(e) === w ? "selected" : ""}>${x.label}</option>`).join("")}</select>
        ${stepSel(e)}
        <button type="button" class="btn btn-small btn-ghost" data-a="fl-q-remove" data-k="${esc(e.key)}" title="Take out of the wizard (idat no longer asks it)" aria-label="Remove ${esc(e.key)} from the wizard">×</button></li>`;
    }).join("");
    // the page as laid out on the grid: questions flow left to right and wrap when a row is full
    const grid = pg.questions.some((e) => widthOf(e) !== "full") ? `<div class="page-grid" aria-label="Layout of page ${pi + 1}">${pg.questions.map((e) =>
      `<span class="page-cell" style="grid-column: span ${WIDTHS[widthOf(e)].cols}" title="${esc(mainByKey(e.key)?.text || "")}">${esc(e.key)}</span>`).join("")}</div>` : "";
    const head = `<div class="order-page"><span class="lbl">Page ${pi + 1} of ${st.pages.length}</span>
      <input class="grow ${st.pages.length > 1 && !(pg.title || "").trim() ? "warn" : ""}" style="flex:1" data-o="${reg(pg)}" data-f="title" data-rerender="view" value="${esc(pg.title || "")}"
        placeholder="${st.pages.length > 1 ? "page title (needed: sidebar, breadcrumb, Back button)" : "page title (optional: the section label is used)"}" aria-label="Title of page ${pi + 1}">
      ${pi > 0 ? `<button type="button" class="btn btn-small" data-a="fl-page-join" data-key="${key}" data-page="${pi}">${pg.questions.length ? `Join with page ${pi}` : "Remove page"}</button>` : ""}</div>
      <div class="edit-row"><input class="grow" style="flex:1" data-o="${reg(pg)}" data-f="description" value="${esc(pg.description || "")}" placeholder="description under the page heading (optional), e.g. What do you want to find out?" aria-label="Description of page ${pi + 1}"></div>`;
    return `<div class="order-block" data-drop-step="${key}" data-drop-page="${pi}">${head}${rows ? `<ol class="order-list">${rows}</ol>${grid}` : `<p class="small muted">No questions on this page yet: move one here with ↑ ↓ or add one below.</p>`}</div>`;
  }).join("");
  return `<h3>Pages and questions <span class="small muted">in wizard order; drag ⠿ to move a question (also to another page or section), or use ↑ ↓; × takes it out of the wizard; “New page from here” splits a page</span></h3>
    ${body}
    <div class="edit-row"><input list="main-keys" size="34" placeholder="+ add MAIN question (moves it here)…" data-a-input="fl-q-add" data-key="${key}" aria-label="Add a MAIN question to ${esc(st.label)}">
      <span class="small muted">added to the last page</span><span class="grow" style="flex:1"></span>
      <button type="button" class="btn btn-small" data-a="fl-page-add" data-key="${key}">+ page</button></div>`;
}

/* ---------- Profile: the fields of the researcher profile and of an affiliation (prefill sources) ---------- */
function renderProfile() {
  const scopes = S.enums.prefill_scopes || {};
  const types = S.enums.input_types || ["text"];
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Profile</h1></div>
    <p class="small muted">The fields a researcher keeps in their account, once, so idat can prefill the MAIN questions that point to them
      (MAIN question → <em>Prefill from</em>) and the researcher can skip those questions. <strong>Researcher profile</strong> fields belong to the
      account; <strong>affiliation</strong> fields belong to each affiliation, and an application uses the selected one (the primary by default).
      <strong>In idat</strong> means idat's models have the field today; the export lists the others as model fields to add.</p>
    ${Object.entries(scopes).map(([sc, label]) => {
      const fields = profileFields().filter((f) => f.scope === sc);
      return `<div class="card section"><div class="card-body">
        <div class="toolbar"><h2 class="grow">${esc(label)} <span class="small muted">${fields.length} fields</span></h2>
          <button type="button" class="btn btn-small" data-a="pf-add" data-scope="${esc(sc)}">+ field</button></div>
        <div class="table-wrap"><table class="ops"><thead><tr><th>Key</th><th>Label</th><th>Input type</th><th>In idat</th><th>Note</th>${sc === "profile" ? `<th title="Falls back to this field of the primary affiliation unless the researcher sets it; fields with the same toggle share one switch">Same as institution</th>` : ""}<th>Prefills</th><th></th></tr></thead><tbody>
        ${fields.map((f) => { const o = reg(f); const users = prefillUsers(fieldId(f)); return `<tr>
          <td><input class="mono" size="14" data-a-input="pf-key" data-o="${o}" value="${esc(f.key)}" aria-label="Key"></td>
          <td><input size="28" data-o="${o}" data-f="label" value="${esc(f.label)}" aria-label="Label"></td>
          <td><select data-o="${o}" data-f="input_type" aria-label="Input type">${types.map((x) => `<option ${f.input_type === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></td>
          <td><input type="checkbox" data-o="${o}" data-f="in_idat" ${f.in_idat ? "checked" : ""} aria-label="In idat's models"></td>
          <td><input size="20" data-o="${o}" data-f="note" value="${esc(f.note || "")}" placeholder="e.g. User.orcid" aria-label="Note"></td>
          ${sc === "profile" ? `<td>${sameAsCell(f, o)}</td>` : ""}
          <td class="chips">${users.map((m) => `<a class="chip" href="#/main/${encodeURIComponent(m.key)}" title="${esc(m.text)}">${esc(m.key)}${m.prefill_suggested ? " ?" : ""}</a>`).join(" ") || `<span class="small muted">none</span>`}</td>
          <td><button type="button" class="btn btn-small btn-danger" data-a="pf-delete" data-o="${o}" ${users.length ? `disabled title="still prefills ${users.length} MAIN question(s)"` : sameAsUsers(fieldId(f)).length ? `disabled title="${esc(sameAsUsers(fieldId(f)).map(fieldId).join(", "))} fall back to it"` : ""}>Delete</button></td></tr>`; }).join("")
        || `<tr><td colspan="${sc === "profile" ? 8 : 7}" class="small muted">No fields yet.</td></tr>`}
        </tbody></table></div></div></div>`;
    }).join("")}`;
}
function sameAsCell(f, o) {
  const aff = profileFields().filter((x) => ["affiliation", "organisation"].includes(x.scope));
  const known = !f.same_as || aff.some((x) => fieldId(x) === f.same_as);
  return `<select data-o="${o}" data-f="same_as" data-rerender="view" aria-label="Same as institution: affiliation field">
      <option value="" ${f.same_as ? "" : "selected"}>no: always the researcher's own</option>
      ${aff.map((x) => `<option value="${esc(fieldId(x))}" ${f.same_as === fieldId(x) ? "selected" : ""}>${esc(x.label)}</option>`).join("")}
      ${known ? "" : `<option selected>${esc(f.same_as)} (unknown)</option>`}</select>
    ${f.same_as ? `<label class="small">toggle <input class="mono" size="10" data-o="${o}" data-f="same_as_toggle" value="${esc(f.same_as_toggle || "")}" aria-label="Toggle name (fields with the same name share one switch)"></label>
      ${(aff.find((x) => fieldId(x) === f.same_as) || {}).input_type !== f.input_type ? `<span class="badge danger" title="input types must match">type differs</span>` : ""}` : ""}`;
}
const pfKeyFrom = (t) => slugify(t).replace(/-/g, "_").replace(/^[^a-z]+/, "") || "field";
function uniquePfKey(scope, base) { let k = base, n = 2; while (profileFields().some((f) => f.scope === scope && f.key === k)) k = `${base}_${n++}`; return k; }

/* ---------- Legal documents ---------- */
function renderLegal(id, params) {
  if (id) return renderLegalDoc(id, params);  // legal.js
  const u = docUsage();
  const qs = shownPlatforms().flatMap((p) => p.questions.filter((q) => q.category === "legal" || (q.consents || []).length).map((q) => ({ p, q })));
  const sel = (o, f, values, cur) => `<select data-o="${o}" data-f="${f}" aria-label="${f}">${values.map((v) => `<option ${cur === v ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Legal</h1><button class="btn" data-legal="fetch-dialog" title="Save new copies of the documents (tools/fetch_legal.py)">Fetch copies…</button>
      <button class="btn" data-a="doc-add">New document</button></div>
    <section id="legal-progress" class="card lv-card" hidden aria-live="polite"></section>
    <p class="small muted">Documents that legal platform questions refer to (terms, policies, agreements), and what each question asks people to
      declare, accept or consent to. Edit the items on the platform question. Save a text copy of each document with
      <code>python3 mappings/tools/fetch_legal.py</code>: it goes to <code>mappings/legal/&lt;id&gt;.txt</code>, and a later run reports which documents changed.</p>
    <div class="card"><div class="table-wrap"><table class="ops"><thead><tr><th>Id</th><th>Document</th><th>Kind / status</th><th>URL</th><th>Copy</th><th>Used by</th><th></th></tr></thead><tbody>
      ${legalDocs().map((d) => { const o = reg(d); const by = u.get(d.id) || [];
        return `<tr><td><input class="mono" size="18" data-a-input="doc-id" data-o="${o}" value="${esc(d.id)}" aria-label="Id"></td>
          <td><input style="width:100%" data-o="${o}" data-f="title" value="${esc(d.title)}" aria-label="Title">
            <input class="small" style="width:100%" data-o="${o}" data-f="publisher" value="${esc(d.publisher || "")}" placeholder="publisher" aria-label="Publisher">
            <textarea rows="2" class="small" style="width:100%" data-o="${o}" data-f="note" placeholder="note" aria-label="Note">${esc(d.note || "")}</textarea></td>
          <td>${sel(o, "kind", S.enums.document_kinds, d.kind)}<br>${sel(o, "status", S.enums.document_statuses, d.status)}
            <div class="small muted">${d.checked ? `checked ${esc(d.checked)}` : ""}</div></td>
          <td><input class="mono small" size="34" data-o="${o}" data-f="url" value="${esc(d.url || "")}" placeholder="https://…" aria-label="URL">
            ${d.url ? `<div><a class="small" href="${esc(d.url)}" target="_blank" rel="noopener">open ↗</a></div>` : ""}</td>
          <td class="small">${legalCopyCell(d)}</td>
          <td class="small">${by.map(({ p, q }) => `<a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(p.name)} ${esc(q.key)}</a>`).join(", ") || `<span class="muted">unused</span>`}</td>
          <td><button class="btn btn-small btn-danger" data-a="doc-del" data-o="${o}" ${by.length ? "disabled title=\"still used\"" : ""}>Delete</button></td></tr>`; }).join("")}
    </tbody></table></div></div>
    ${lgHandoverHtml(params ? params.get("handover") : "")}
    <h2>What each question asks people to agree to</h2>
    <div class="card"><div class="table-wrap"><table class="ops"><thead><tr><th>Platform</th><th>Question</th><th>Items</th></tr></thead><tbody>
      ${qs.map(({ p, q }) => `<tr><td>${esc(p.name)}</td><td><a href="#/platform/${p.slug}?q=${encodeURIComponent(q.key)}">${esc(q.key)}</a>
          <span class="res-dot" style="background:${RES_COLORS[q.resolution]}"></span><span class="small">${esc(RES_LABELS[q.resolution] || q.resolution)}</span>${q.decided_by === "suggestion" ? ` <span class="badge warning">suggestion</span>` : ""}
          ${q.required === false ? `<span class="badge">optional</span>` : ""}<div class="small muted">${esc(q.text.slice(0, 160))}${q.text.length > 160 ? "…" : ""}</div></td>
        <td>${(q.consents || []).length ? `<ul class="small consent-list">${q.consents.map((c) => `<li><strong>${esc(CONSENT_LABELS[c.kind] || c.kind)}</strong>${c.optional ? ` <span class="badge">optional</span>` : ""}: ${esc(c.text)}
          ${(c.docs || []).length ? `<div class="chips">${c.docs.map((id) => `<span class="chip">${docLink(id)}</span>`).join("")}</div>` : ""}
          ${(c.passages || []).length ? `<div class="chips"><span class="muted">clauses:</span>${c.passages.map((r) => `<span class="chip"><a href="${passageHref(r)}">${esc(passageByRef(r)?.label || r)}</a></span>`).join("")}</div>` : ""}</li>`).join("")}</ul>` : `<span class="small warn-text">nothing recorded yet</span>`}</td></tr>`).join("")}
    </tbody></table></div></div>${ecDocsHtml()}`;
}
// Commission documents, newest first, filtered by platform (S.ecFilter). Cited by tips/cards with their id.
function ecDocsHtml() {
  const src = S.data.ec_source || {};
  const cited = new Map();
  for (const obj of [...mains(), ...(S.data.categories || [])]) for (const x of [...(obj.tips || []), ...(obj.cards || [])]) if (x.doc) cited.set(x.doc, (cited.get(x.doc) || 0) + 1);
  const f = S.ecFilter || "";
  const rows = ecDocs().filter((d) => !f || (d.platforms || []).includes(f)).slice().reverse();
  return `<h2>European Commission: DSA enforcement documents</h2>
    <p class="small muted">From the Commission's <a href="${esc(src.url || "#")}" target="_blank" rel="noopener">list of designated VLOPs and VLOSEs</a>
      (page updated ${esc(src.updated || "?")}, read ${esc(src.checked || "never")}). Update with <code>python3 mappings/tools/ec_documents.py --fetch</code>;
      formwatch's info page <code>ec_vlops</code> shows when the page changes. Cite one in a help tip or card with its id.</p>
    <div class="edit-row small"><label>Platform <select data-a="ec-filter" aria-label="Filter by platform"><option value="">all (${ecDocs().length})</option>
      ${platforms12().map((p) => `<option value="${esc(p.slug)}" ${f === p.slug ? "selected" : ""}>${esc(p.name)} (${ecDocs().filter((d) => (d.platforms || []).includes(p.slug)).length})</option>`).join("")}</select></label></div>
    <div class="card"><div class="table-wrap"><table class="ops"><thead><tr><th>Date</th><th>Services</th><th>Action</th><th>Document</th><th>Copy</th><th>Id</th></tr></thead><tbody>
      ${rows.map((d) => `<tr${d.status !== "listed" ? ` class="muted"` : ""}><td class="mono small">${esc(d.date)}</td><td class="small">${esc((d.services || []).join(", "))}</td>
        <td class="small">${esc(d.action)}${d.status !== "listed" ? ` <span class="badge warning">no longer listed</span>` : ""}</td>
        <td class="small"><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.kind)} ↗</a></td>
        <td class="small">${d.snapshot ? `<code>${esc(d.snapshot.file)}</code>` : `<span class="muted">none</span>`}</td>
        <td class="mono small">${esc(d.id)}${cited.get(d.id) ? ` <span class="badge">cited ${cited.get(d.id)}×</span>` : ""}</td></tr>`).join("")}
    </tbody></table></div></div>`;
}

/* ---------- Issues ---------- */
function renderIssues() {
  const g = issues();
  app().innerHTML = `<div class="toolbar"><h1 class="grow">Issues</h1><span class="small muted">Editing ${esc(S.file)}</span></div>
    <div class="issues">${Object.entries(g).map(([id, grp]) => `
      <details ${grp.items.length && ["errors", "multi", "keys"].includes(id) ? "open" : ""}>
        <summary><span class="badge ${grp.items.length ? grp.tone : "success"}">${grp.items.length}</span> ${esc(grp.title)}</summary>
        ${grp.items.length ? `<ul>${grp.items.map((i) => `<li><a href="${i.href}">${esc(i.text)}</a></li>`).join("")}</ul>` : ""}
      </details>`).join("")}</div>`;
}

/* ---------- events ---------- */
function onField(el) {
  const obj = S.reg[+el.dataset.o];
  if (!obj) return;
  const f = el.dataset.f; const t = el.dataset.t;
  let v = el.type === "checkbox" ? el.checked : el.value;
  // a MAIN question that changes group moves after the group's last member (its wizard place stays)
  if (f === "category" && "origin" in obj && v !== obj.category && catByKey(v)) {
    placeInGroup(obj, v); touch(obj); markDirty(); refreshPreviews();
    if (el.dataset.rerender === "view") route();
    return;
  }
  if (t === "list") v = v.split("\n").map((x) => x.trim()).filter(Boolean);
  if (t === "nullable") v = v.trim() || null;
  if (t === "bool") v = v === "true";
  if (t === "tribool") v = v === "" ? null : v === "true";
  if (t === "int") { const n = parseInt(v, 10); if (Number.isInteger(n) && n >= 0) obj[f] = n; else delete obj[f]; v = obj[f]; }
  if (t !== "int") obj[f] = v;
  if (f === "prefill") { if (!v) delete obj.prefill; obj.prefill_suggested = false; }
  if (f === "same_as") {
    if (!v) { delete obj.same_as; delete obj.same_as_toggle; }
    else if (!obj.same_as_toggle) obj.same_as_toggle = (profileFields().find((x) => x !== obj && x.same_as_toggle) || {}).same_as_toggle || "location";
  }
  // editing a suggested help text counts as reviewing it
  if ("suggested" in obj && ["title", "body", "tone", "platform", "eyebrow", "footer"].includes(f)) obj.suggested = false;
  touch(obj);
  if ("origin" in obj && "category" in obj && ["text", "category", "input_type", "options", "granularity", "help", "comments"].includes(f)) obj.edited = true;
  if ("suggested" in obj && ["path", "match", "term"].includes(f)) obj.suggested = false;
  if (f === "parent") { obj.parent_suggested = false; if (obj.parent === obj.key || descendants(obj.key).has(obj.parent)) { alert("That would make the question its own ancestor."); obj.parent = ""; } }
  markDirty(); refreshPreviews();
  if (el.dataset.rerender === "view") route();
  if (el.dataset.rerender === "row") { const p = S.reg[+el.closest("[data-p]").dataset.p]; rerenderRow(p, obj); }
}

/* ---------- MAIN key suggestions for "add MAIN key…" ---------- */
const SG = { active: -1 };
const STOP = new Set("a an and any are as at be by can do does for from has have how if in is it its of on or other please provide that the their them this to was what which will with you your yes no".split(" "));
// word forms shared by platform texts and MAIN keys: plurals, BE/AE spelling and the key abbreviations
function stem(w) {
  if (w.startsWith("organi") || w === "org") return "organisation";
  if (w.startsWith("collab")) return "collab";
  if (w === "addr") return "address";
  if (w === "acc") return "access";
  return w.length > 4 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w;
}
const words = (t) => String(t || "").toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !STOP.has(w)).map(stem);
const mainWords = (m) => new Set([...words(m.text), ...words(m.key.replace(/-/g, " "))]);
// Typed text matches keys first (prefix, then anywhere), then titles.
function rankTyped(pool, typed) {
  const t = typed.trim().toLowerCase();
  const rank = (m) => (m.key.toLowerCase().startsWith(t) ? 0 : m.key.toLowerCase().includes(t) ? 1 : m.text.toLowerCase().includes(t) ? 2 : 9);
  return pool.map((m) => ({ m, r: rank(m) })).filter((x) => x.r < 9).sort((a, b) => a.r - b.r || a.m.key.localeCompare(b.m.key)).slice(0, 10).map((x) => x.m);
}
// With nothing typed: the MAIN questions whose wording is closest to ref.text.
function rankSimilar(pool, ref) {
  // rare words count more (idf): "research" is in many MAIN questions, "duration" in few
  const all = mains().map(mainWords); const df = new Map();
  for (const ws of all) for (const w of ws) df.set(w, (df.get(w) || 0) + 1);
  const idf = (w) => Math.log((all.length + 1) / ((df.get(w) || 0) + 1));
  const qw = new Set(words(ref.text));
  const scored = pool.map((m) => {
    let score = 0; for (const w of mainWords(m)) if (qw.has(w)) score += idf(w);
    if (score && m.category === ref.category) score += 0.5;
    return { m, score };
  }).filter((x) => x.score > 1.5).sort((a, b) => b.score - a.score);
  const best = scored[0]?.score || 0;
  return scored.filter((x) => x.score >= best * 0.4).slice(0, 8).map((x) => x.m);
}
// "add MAIN key…" on a platform question
function suggestions(q, typed) {
  const pool = mains().filter((m) => !q.src.includes(m.key));
  if (typed.trim()) return rankTyped(pool, typed).map((m) => ({ m }));
  // the parts of the composites it takes from come first (adding one narrows the pick, see addSource)
  const parts = partGroups(q).flatMap((r) => partsOf(r).filter((k) => !q.src.includes(k)).map((k) => ({ m: mainByKey(k), head: `Parts of ${r}` })));
  const pk = new Set(parts.map((x) => x.m.key));
  return [...parts, ...rankSimilar(pool.filter((m) => !pk.has(m.key)), { text: `${q.text} ${q.details || ""}`, category: q.category }).map((m) => ({ m, head: "Similar MAIN questions" }))];
}
// "+ attribute" on a MAIN question: its narrower questions first (e.g. funding-country for funding-sources),
// then questions with similar wording
function attrSuggestions(m, typed) {
  const taken = new Set([m.key, ...listItems(m)]);
  const pool = mains().filter((x) => !taken.has(x.key) && !isList(x));
  if (typed.trim()) return rankTyped(pool, typed).map((x) => ({ m: x }));
  const narrower = [...descendants(m.key)].map(mainByKey).filter((x) => x && !taken.has(x.key));
  const nk = new Set(narrower.map((x) => x.key));
  return [...narrower.map((x) => ({ m: x, head: "Narrower questions" })),
    ...rankSimilar(pool.filter((x) => !nk.has(x.key)), { text: m.text, category: m.category }).map((x) => ({ m: x, head: "Similar MAIN questions" }))];
}
const SUGGEST_INPUTS = new Set(["src-add", "fld-search"]);
function openSuggest(input) {
  const obj = S.reg[+input.dataset.o]; if (!obj) return;
  const list = input.dataset.aInput === "fld-search" ? attrSuggestions(obj, input.value) : suggestions(obj, input.value);
  closeSuggest(input);
  if (!list.length) return;
  if (SG.active >= list.length) SG.active = list.length - 1;
  const ul = document.createElement("ul");
  ul.className = "suggest"; ul.setAttribute("role", "listbox");
  ul.innerHTML = list.map(({ m, head }, i) => (head && head !== list[i - 1]?.head ? `<li class="suggest-head" aria-hidden="true">${esc(head)}</li>` : "") +
    `<li role="option" data-key="${esc(m.key)}" aria-selected="${i === SG.active}"><code>${esc(m.key)}</code><span class="muted small">${esc(m.text)}</span></li>`).join("");
  input.after(ul); input.setAttribute("aria-expanded", "true");
}
function pickSuggestion(input) { (input.dataset.aInput === "fld-search" ? addAttribute : addSource)(input); }
// An item: an existing MAIN question, or for text that is no MAIN key a new MAIN question in the list's group.
function addAttribute(input) {
  const m = S.reg[+input.dataset.o];
  const raw = input.value.split(" — ")[0].trim(); if (!raw) return;
  let x = mainByKey(raw);
  if (x && listItems(m).includes(x.key)) { alert(`“${x.key}” is already an item.`); return; }
  if (x && isList(x)) { alert(`“${x.key}” is a list itself.`); return; }
  if (x && listOf(x.key) && !confirm(`${x.key} is an entry question of ${listOf(x.key).key}. Move it to ${m.key}?`)) return;
  if (!x) {
    const key = promptKey(`${m.key.split("-")[0]}-${slugify(raw)}`); if (!key) return;
    x = createMain({ key, text: raw, category: m.category, comments: `each entry of ${m.key}` });
  }
  const old = listOf(x.key); if (old) removeItem(old, x.key);
  unplace(x.key); // asked in the list's card
  if (!isList(m)) { m.input_type = "list"; m.options = []; }
  m.card = m.card || newCard();
  m.card.questions.push({ key: x.key, width: "full" }); m.edited = true; markDirty(); route();
  const again = document.querySelector('[data-a-input="fld-search"]'); if (again) again.focus();
}
// take an item out of a list's card and out of every platform question's chosen items
function removeItem(m, k) {
  m.card.questions = m.card.questions.filter((e) => e.key !== k);
  m.card.name_from = (m.card.name_from || []).filter((x) => x !== k);
  if (m.link_by === k) m.link_by = null;
  for (const p of platforms()) for (const q of p.questions) { const l = listQ(q, m.key); if (l && l.items) l.items = l.items.filter((x) => x !== k); }
}
// after the card's order changed: chosen items follow it
function sortChosen(m) {
  const it = listItems(m);
  for (const p of platforms()) for (const q of p.questions) { const l = listQ(q, m.key); if (l && l.items) l.items = it.filter((k) => l.items.includes(k)); }
}
function closeSuggest(input) {
  input.parentElement.querySelectorAll(".suggest").forEach((x) => x.remove());
  input.setAttribute("aria-expanded", "false");
}
function suggestKey(ev) {
  const input = ev.target; const items = [...(input.parentElement.querySelectorAll(".suggest li[data-key]") || [])];
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
    ev.preventDefault();
    if (!items.length) { openSuggest(input); return; }
    // -1 = back in the input; wraps around at both ends
    SG.active = ev.key === "ArrowDown" ? (SG.active + 1 >= items.length ? -1 : SG.active + 1) : (SG.active - 1 < -1 ? items.length - 1 : SG.active - 1);
    items.forEach((li, i) => li.setAttribute("aria-selected", String(i === SG.active)));
    if (SG.active >= 0) items[SG.active].scrollIntoView({ block: "nearest" });
  } else if (ev.key === "Enter") {
    ev.preventDefault();
    if (SG.active >= 0 && items[SG.active]) input.value = items[SG.active].dataset.key;
    SG.active = -1; pickSuggestion(input);
  } else if (ev.key === "Escape") { closeSuggest(input); SG.active = -1; }
}

function addSource(input) {
  const q = S.reg[+input.dataset.o]; const p = S.reg[+input.dataset.p];
  const key = input.value.split(" — ")[0].trim();
  if (!key) return;
  if (!mainByKey(key)) {
    if (!confirm(`“${key}” is not a MAIN question. Create it?`)) return;
    createMain({ key, text: q.text, category: q.category, input_type: q.input_type, options: q.options,
      comments: `created from ${p.name} ${q.key}` });
  }
  // a part of a broader pick narrows it; a broader question replaces its parts (never both: counted twice)
  const below = descendants(key);
  if (q.src.includes(key)) { /* already there */ } else if (coveredBy(q, key)) togglePart(q, rootOf(key), key);
  else if (q.src.some((k) => below.has(k))) {
    const at = q.src.findIndex((k) => below.has(k));
    q.src = q.src.filter((k) => !below.has(k)); q.src.splice(at, 0, key);
  } else q.src.push(key);
  syncList(q); touch(q); markDirty(); rerenderRow(p, q);
  const again = document.querySelector(`#q-${CSS.escape(q.key)} [data-a-input="src-add"]`); if (again) again.focus();
}

function createMain(fields) {
  const m = { key: "", text: "", category: "general", input_type: "text", options: [], granularity: "general",
    help: "", comments: "", orda: newOrda(), parent: "", checklist: [], tips: [], cards: [], origin: "new", status: "draft", ...fields };
  mains().push(m); refreshDatalists(); return m;
}

function promptKey(suggestion, current = null) {
  const key = (prompt("MAIN question key (lowercase, hyphens):", suggestion) || "").trim();
  if (!key) return null;
  if (key !== current && mainByKey(key)) { alert(`“${key}” already exists.`); return null; }
  if (!KEY_RE.test(key) && !confirm(`“${key}” is not a valid identifier (letters, digits, hyphens). Use it anyway?`)) return null;
  return key;
}

const actions = {
  "used-fold"(el) { // fold a group of the "Used by" table in place; remember it like the sections
    const id = el.dataset.g; const open = !usedGroupOpen(id);
    const set = id.startsWith("used-attr-") ? S.opened : S.closed;
    (id.startsWith("used-attr-") ? open : !open) ? set.add(id) : set.delete(id);
    store.set("localStorage", "mapper.opened", [...S.opened]); store.set("localStorage", "mapper.closed", [...S.closed]);
    el.setAttribute("aria-expanded", open);
    el.closest("tbody").querySelectorAll("tr:not(.group)").forEach((tr) => { tr.hidden = !open; });
  },
  "help-add"(el) {
    const obj = S.reg[+el.dataset.o]; const list = el.dataset.list;
    if (list === "tips") { let n = (obj.tips || []).length + 1; while ((obj.tips || []).some((t) => t.id === `tip-${n}`)) n++; obj.tips = [...(obj.tips || []), { id: `tip-${n}`, title: "", body: "", source: "", url: "" }]; }
    else obj.cards = [...(obj.cards || []), { tone: "tip", platform: "", body: "", footer: "" }];
    markDirty(); route();
  },
  "help-del"(el) {
    const obj = S.reg[+el.dataset.o]; const list = obj[el.dataset.list]; const x = list[+el.dataset.i];
    // rejecting a suggestion needs no confirmation; a card from a form limit is not offered again
    if (!isSuggested(x) && (x.body || x.title) && !confirm("Remove this help text?")) return;
    if (x.from_limits) obj.limit_cards_rejected = [...new Set([...(obj.limit_cards_rejected || []), x.from_limits])];
    list.splice(+el.dataset.i, 1); markDirty(); route();
  },
  "pf-add"(el) {
    const sc = el.dataset.scope; profileFields().push({ scope: sc, key: uniquePfKey(sc, "new_field"), label: "New field", input_type: "text", in_idat: false, note: "" });
    markDirty(); route();
  },
  "pf-delete"(el) {
    const f = S.reg[+el.dataset.o]; if (prefillUsers(fieldId(f)).length || sameAsUsers(fieldId(f)).length) return;
    S.data.profile_fields = profileFields().filter((x) => x !== f); markDirty(); route();
  },
  // a profile field made from a MAIN question (its text and input type), which then prefills from it
  "pf-from-main"(el) {
    const m = S.reg[+el.dataset.o];
    const sc = (prompt(`Which part of the profile holds “${m.text}”?\n${Object.entries(S.enums.prefill_scopes || {}).map(([k, v]) => `${k}: ${v}`).join("\n")}`, "profile") || "").trim();
    if (!sc) return;
    if (!(S.enums.prefill_scopes || {})[sc]) { alert(`“${sc}” is not one of: ${Object.keys(S.enums.prefill_scopes || {}).join(", ")}.`); return; }
    const f = { scope: sc, key: uniquePfKey(sc, pfKeyFrom(m.key)), label: m.text, input_type: m.input_type || "text", in_idat: false, note: `from MAIN ${m.key}` };
    profileFields().push(f); m.prefill = fieldId(f); m.prefill_suggested = false; markDirty(); route();
  },
  "meta-accept"(el) { const p = S.reg[+el.dataset.o]; delete p.meta_suggested; markDirty(); route(); },
  "prefill-accept"(el) { const m = S.reg[+el.dataset.o]; m.prefill_suggested = false; m.edited = true; markDirty(); route(); },
  // a rejected prefill suggestion is not suggested again (suggest_prefill.py)
  "prefill-reject"(el) {
    const m = S.reg[+el.dataset.o]; m.prefill_rejected = m.prefill; delete m.prefill; m.prefill_suggested = false; m.edited = true; markDirty(); route();
  },
  "limit-cards-add"(el) {
    const m = S.reg[+el.dataset.o]; m.cards = [...(m.cards || []), ...limitCardState(m).fresh]; markDirty(); route();
  },
  "limit-cards-update"(el) {
    const m = S.reg[+el.dataset.o];
    for (const d of limitCardState(m).stale) { const c = m.cards.find((x) => x.from_limits === d.from_limits); Object.assign(c, { body: d.body, footer: d.footer, suggested: true }); }
    markDirty(); route();
  },
  md(el) { const ta = app().querySelector(`textarea[data-md-target="${el.dataset.for}"]`); if (ta) applyMd(ta, el.dataset.md); },
  "limit-cards-unreject"(el) { const m = S.reg[+el.dataset.o]; delete m.limit_cards_rejected; markDirty(); route(); },
  "help-move"(el) {
    const list = S.reg[+el.dataset.o][el.dataset.list]; const i = +el.dataset.i; const j = i + +el.dataset.dir;
    [list[i], list[j]] = [list[j], list[i]]; markDirty(); route();
  },
  "help-accept"(el) { S.reg[+el.dataset.o].suggested = false; markDirty(); route(); },
  "live-accept"(el) { const q = S.reg[+el.dataset.o]; q.live_key_suggested = false; touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "live-unlink"(el) { const q = S.reg[+el.dataset.o]; delete q.live_key; delete q.live_key_suggested; touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "cons-accept"(el) { const q = S.reg[+el.dataset.o]; q.constraints_suggested = false; touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "val-strictest"(el) {
    const m = S.reg[+el.dataset.o]; const st = strictest(m); const v = { ...(m.validation || {}) };
    for (const k of ["max_chars", "max_words", "max_mb", "max_files"]) if (st[k]) v[k] = st[k].v;
    m.validation = v; markDirty(); route();
  },
  "grp-add"() {
    const key = (prompt("Group key (lowercase, digits, underscores), e.g. personal_information:") || "").trim();
    if (!key) return;
    if (!/^[a-z][a-z0-9_]*$/.test(key) || S.data.categories.some((c) => c.key === key)) { alert(`“${key}” is not a valid key or exists already.`); return; }
    S.data.categories.push({ key, label: keyLabel(key), description: "", legacy: [] });
    S.opened.add(`grp-${key}`); markDirty(); route();
  },
  "grp-move"(el) {
    const cats = S.data.categories; const i = +el.dataset.i; const j = i + +el.dataset.dir;
    [cats[i], cats[j]] = [cats[j], cats[i]]; markDirty(); route();
  },
  "grp-rename"(el) {
    const c = S.reg[+el.dataset.o];
    const key = (prompt(`New key for “${c.label}” (lowercase, digits, underscores):`, c.key) || "").trim();
    if (!key || key === c.key) return;
    if (!/^[a-z][a-z0-9_]*$/.test(key) || S.data.categories.some((x) => x.key === key)) { alert(`“${key}” is not a valid key or exists already.`); return; }
    for (const m of mains()) if (m.category === c.key) { m.category = key; m.edited = true; }
    for (const p of platforms()) for (const q of p.questions) if (q.category === c.key) q.category = key;
    c.key = key; markDirty(); route();
  },
  "grp-merge"(el) {
    const c = S.reg[+el.dataset.o]; const others = S.data.categories.filter((x) => x !== c);
    const key = (prompt(`Merge “${c.label}” into which group? Its questions and old keys move there.\n${others.map((x) => `${x.key} (${x.label})`).join("\n")}`) || "").trim();
    const t = others.find((x) => x.key === key); if (!t) { if (key) alert(`No group “${key}”.`); return; }
    for (const m of mains()) if (m.category === c.key) { m.category = t.key; m.edited = true; }
    for (const p of platforms()) for (const q of p.questions) if (q.category === c.key) q.category = t.key;
    t.legacy = [...new Set([...(t.legacy || []), ...(c.legacy || [])])];
    S.data.categories = S.data.categories.filter((x) => x !== c); markDirty(); route();
  },
  "fl-add"() {
    const key = (prompt("Section key (lowercase, digits, underscores), e.g. research_project:") || "").trim();
    if (!key) return;
    if (!/^[a-z][a-z0-9_]*$/.test(key) || stepByKey(key)) { alert(`“${key}” is not a valid key or exists already.`); return; }
    flowSteps().push({ key, label: keyLabel(key), icon: "layout-grid", description: "", tips: [], cards: [], pages: [{ title: "", questions: [] }] });
    S.opened.add(`fl-${key}`); markDirty(); route();
  },
  "fl-move"(el) {
    const steps = flowSteps(); const i = +el.dataset.i; const j = i + +el.dataset.dir;
    [steps[i], steps[j]] = [steps[j], steps[i]]; markDirty(); route();
  },
  "fl-rename"(el) {
    const st = S.reg[+el.dataset.o];
    const key = (prompt(`New key for “${st.label}” (lowercase, digits, underscores):`, st.key) || "").trim();
    if (!key || key === st.key) return;
    if (!/^[a-z][a-z0-9_]*$/.test(key) || stepByKey(key)) { alert(`“${key}” is not a valid key or exists already.`); return; }
    if (S.opened.has(`fl-${st.key}`)) S.opened.add(`fl-${key}`);
    st.key = key; markDirty(); route();
  },
  "fl-delete"(el) {
    const st = S.reg[+el.dataset.o]; const n = st.pages.reduce((a, pg) => a + pg.questions.length, 0);
    if (!confirm(`Delete the section “${st.label}”?${n ? `\nIts ${n} questions are no longer asked (they stay in their groups; add them to another section).` : ""}${(st.tips || []).length + (st.cards || []).length ? "\nIts help goes too." : ""}`)) return;
    S.data.flow = flowSteps().filter((x) => x !== st); markDirty(); route();
  },
  // ↑ / ↓ in a step's question list; at a page edge the question moves to the neighbouring page instead
  "fl-q-move"(el) {
    const at = placeOf(el.dataset.k); if (!at) return;
    const dir = +el.dataset.dir; const qs = at.pg.questions; const j = at.i + dir;
    if (j >= 0 && j < qs.length) [qs[at.i], qs[j]] = [qs[j], qs[at.i]];
    else if (dir < 0 && at.pi > 0) { qs.splice(at.i, 1); at.st.pages[at.pi - 1].questions.push(at.e); }
    else if (dir > 0 && at.pi < at.st.pages.length - 1) { qs.splice(at.i, 1); at.st.pages[at.pi + 1].questions.unshift(at.e); }
    else return;
    markDirty(); route();
  },
  "fl-q-remove"(el) { if (unplace(el.dataset.k)) { markDirty(); route(); } },
  // a new page starts with this question; the rest of its page follows it
  "fl-break"(el) {
    const at = placeOf(el.dataset.k); if (!at || at.i === 0) return;
    at.st.pages.splice(at.pi + 1, 0, { title: "", questions: at.pg.questions.splice(at.i) });
    markDirty(); route();
  },
  "fl-page-add"(el) {
    const st = stepByKey(el.dataset.key); if (!st) return;
    st.pages.push({ title: "", questions: [] }); markDirty(); route();
  },
  // join page i with page i-1 (the page's title goes)
  "fl-page-join"(el) {
    const st = stepByKey(el.dataset.key); const i = +el.dataset.page; if (!st || i < 1) return;
    const [pg] = st.pages.splice(i, 1); st.pages[i - 1].questions.push(...pg.questions);
    markDirty(); route();
  },
  "grp-delete"(el) {
    const c = S.reg[+el.dataset.o];
    if (!confirm(`Delete the empty group “${c.label}”?`)) return;
    S.data.categories = S.data.categories.filter((x) => x !== c); markDirty(); route();
  },
  "consent-add"(el) {
    const q = S.reg[+el.dataset.o]; q.consents = [...(q.consents || []), { kind: "agreement", text: "", docs: [] }];
    markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "consent-del"(el) {
    const q = S.reg[+el.dataset.o]; q.consents.splice(+el.dataset.i, 1); if (!q.consents.length) delete q.consents;
    markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "consent-pass-del"(el) {
    const q = S.reg[+el.dataset.o]; const c = q.consents[+el.dataset.c]; c.passages.splice(+el.dataset.i, 1);
    if (!c.passages.length) delete c.passages; markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "consent-doc-del"(el) {
    const q = S.reg[+el.dataset.o]; q.consents[+el.dataset.c].docs.splice(+el.dataset.i, 1);
    markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "doc-add"() {
    let n = 1; while (docById(`new-document-${n}`)) n++;
    legalDocs().push({ id: `new-document-${n}`, publisher: "", title: "", kind: "terms", url: "", status: "not-found", checked: "", note: "" });
    markDirty(); refreshDatalists(); route();
  },
  "doc-del"(el) {
    const d = S.reg[+el.dataset.o];
    if (!confirm(`Delete the legal document “${d.title || d.id}”?`)) return;
    S.data.legal_documents = legalDocs().filter((x) => x !== d); markDirty(); refreshDatalists(); route();
  },
  res(el) {
    const q = S.reg[+el.dataset.o]; const p = S.reg[+el.dataset.p];
    q.resolution = el.dataset.res; touch(q);
    markDirty(); rerenderRow(p, q);
  },
  "vmap-del"(el) {
    const q = S.reg[+el.dataset.o]; const k = el.dataset.k;
    VM_ADDED.get(q)?.delete(k);
    if (q.value_map && k in q.value_map) { const vm = { ...q.value_map }; delete vm[k]; if (Object.keys(vm).length) q.value_map = vm; else delete q.value_map; }
    touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "src-del"(el) {
    const q = S.reg[+el.dataset.o]; const [gone] = q.src.splice(+el.dataset.i, 1);
    syncList(q);
    touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "src-left"(el) {
    const q = S.reg[+el.dataset.o]; const i = +el.dataset.i;
    [q.src[i - 1], q.src[i]] = [q.src[i], q.src[i - 1]]; touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "part-toggle"(el) {
    const q = S.reg[+el.dataset.o]; const r = el.dataset.k;
    if (!OPEN_PARTS.has(q)) OPEN_PARTS.set(q, new Set());
    OPEN_PARTS.get(q).add(r);
    togglePart(q, r, el.dataset.pk); syncList(q); touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  "part-whole"(el) {
    const q = S.reg[+el.dataset.o];
    takeWhole(q, el.dataset.k); syncList(q); touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
  },
  // "+ condition": the next part of the workbook condition that is not structured yet, else an empty one
  "cond-add"(el) {
    const q = S.reg[+el.dataset.o]; const p = S.reg[+el.dataset.p];
    const known = (c) => c && p.questions.some((x) => x.key === c.question_id);
    const have = new Set(q.conditions.map((c) => c.question_id));
    const guess = condParts(q.condition_raw).map(parseCondPart).find((c) => known(c) && !have.has(c.question_id));
    q.conditions.push(guess || { question_id: p.questions[0].key, operator: "eq", value: "" }); touch(q);
    markDirty(); rerenderRow(p, q);
  },
  // a value of an "is one of" / "is none of" condition, kept in the order of the question's options
  "cond-val"(el) {
    const c = S.reg[+el.dataset.o]; const q = S.reg[+el.dataset.q]; const p = S.reg[+el.dataset.p];
    const opts = p.questions.find((x) => x.key === c.question_id)?.options || [];
    const cur = new Set(Array.isArray(c.value) ? c.value : []);
    cur.has(el.dataset.v) ? cur.delete(el.dataset.v) : cur.add(el.dataset.v);
    c.value = [...opts.filter((v) => cur.has(v)), ...[...cur].filter((v) => !opts.includes(v))];
    touch(q); markDirty(); rerenderRow(p, q);
  },
  "cond-del"(el) { const q = S.reg[+el.dataset.o]; q.conditions.splice(+el.dataset.i, 1); touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  review(el) { const q = S.reg[+el.dataset.o]; q.review = el.checked ? "done" : "todo"; touch(q); markDirty(); rerenderRow(S.reg[+el.dataset.p], q); },
  "review-all"(el) {
    const p = S.reg[+el.dataset.p]; const vis = visibleQuestions(p).filter((q) => q.resolution !== "open");
    if (!confirm(`Mark ${vis.length} visible decided questions as reviewed? (Open ones are skipped.)`)) return;
    vis.forEach((q) => { q.review = "done"; }); markDirty(); route();
  },
  "svc-add"(el) {
    const p = S.reg[+el.dataset.p]; const name = (prompt(`Name of the platform (e.g. ${p.name} Maps):`) || "").trim(); if (!name) return;
    const key = slugify(name); const taken = platforms().some((x) => svcOf(x).some((v) => v.key === key));
    if (!key || taken) { alert(`“${key}” exists already.`); return; }
    // the first extra platform: the form itself stays one of its platforms
    if (!svcOf(p).length && !confirm(`Is ${p.name} (the form) itself one of the platforms? OK adds it too, Cancel adds only “${name}”.`)) p.services = [];
    else if (!svcOf(p).length) p.services = [{ key: p.slug, name: p.name, option: "" }];
    p.services.push({ key, name, option: "" }); markDirty(); route();
  },
  "svc-del"(el) {
    const p = S.reg[+el.dataset.p]; const v = svcOf(p)[+el.dataset.i]; if (!v || !confirm(`Remove ${v.name} from ${p.name}?`)) return;
    p.services.splice(+el.dataset.i, 1);
    for (const q of p.questions) if (q.services) q.services = q.services.filter((k) => k !== v.key);
    if (!p.services.length) { delete p.services; delete p.service_question; for (const q of p.questions) delete q.services; }
    markDirty(); route();
  },
  "q-svc"(el) {
    const p = S.reg[+el.dataset.p]; const q = S.reg[+el.dataset.o]; const k = el.dataset.k; const all = svcOf(p).map((v) => v.key);
    if (!k) delete q.services;
    else {
      const cur = new Set(q.services || all); cur.has(k) ? cur.delete(k) : cur.add(k);
      if (all.every((x) => cur.has(x))) delete q.services; else q.services = all.filter((x) => cur.has(x));
    }
    touch(q); markDirty(); rerenderRow(p, q);
  },
  "pq-add"(el) {
    const p = S.reg[+el.dataset.p]; const i = el.dataset.after ? p.questions.findIndex((x) => x.key === el.dataset.after) : -1;
    const near = p.questions[i] || p.questions[0] || {};
    const q = { key: "", section: near.section || "", text: "", input_type: "text", type_raw: "", category: near.category || "general", required: true,
      options: [], details: "", comments: "", linked_docs: "", condition_raw: "", conditions: [], resolution: "open", src: [], operation: null,
      relation: "same", review: "todo", note: "", decided_by: "editor", origin: "editor" };
    const seq = sequentialKeys(p);
    if (!seq) q.key = suffixKey(p, i >= 0 ? p.questions[i].key : "");
    p.questions.splice(i + 1, 0, q);
    const moved = seq ? renumber(p) - 1 : 0;
    S.f.pSearch = ""; S.f.pRes = ""; S.f.pTodo = false;
    markDirty(); route();
    setStatus(`Added ${q.key}${moved > 0 ? `; ${moved} question${moved > 1 ? "s" : ""} below renumbered` : ""}`, "dirty");
    const el2 = document.getElementById(`q-${q.key}`);
    if (el2) { el2.scrollIntoView({ block: "center" }); el2.querySelector('[data-f="text"]')?.focus(); }
  },
  "pq-delete"(el) {
    const p = S.reg[+el.dataset.p]; const q = S.reg[+el.dataset.o];
    if (q.origin !== "editor") return;
    const refs = p.questions.filter((x) => (x.conditions || []).some((c) => c.question_id === q.key)).map((x) => x.key);
    if (!confirm(`Delete ${q.key}${q.text ? ` (“${q.text}”)` : ""}?${sequentialKeys(p) ? " The keys below move down by one." : ""}${refs.length ? `\nConditions on ${refs.join(", ")} refer to it and are removed.` : ""}`)) return;
    for (const x of p.questions) x.conditions = (x.conditions || []).filter((c) => c.question_id !== q.key);
    const seq = sequentialKeys(p);
    p.questions.splice(p.questions.indexOf(q), 1); if (seq) renumber(p); markDirty(); route();
  },
  "main-from-q"(el) {
    const q = S.reg[+el.dataset.o]; const p = S.reg[+el.dataset.p];
    const key = promptKey(slugify(q.text)); if (!key) return;
    createMain({ key, text: q.text, category: q.category, input_type: q.input_type, options: q.options,
      granularity: q.resolution === "platform-specific" ? "platform-specific" : "general",
      comments: `created from ${p.name} ${q.key}` });
    q.resolution = "mapped"; if (!q.src.includes(key)) q.src.push(key); touch(q);
    markDirty(); rerenderRow(p, q);
  },
  "main-new"() {
    const key = promptKey(""); if (!key) return;
    createMain({ key }); markDirty(); location.hash = `#/main/${encodeURIComponent(key)}`;
  },
  "other-link"(el) {
    const m = S.reg[+el.dataset.o];
    const option = (m.options || []).find(isOtherLike);
    if (!option) return;
    let t = mainByKey(`${m.key}-other`);
    if (t && (t.input_type !== "text" || (ruleOf(t) && firstQ(t) !== m.key))) t = null;
    if (!t) {
      const key = promptKey(`${m.key}-other`); if (!key) return;
      t = createMain({ key, text: `${m.text} (${option})`, category: m.category, granularity: m.granularity, comments: `free text for “${option}” in ${m.key}` });
      placeAfter(t, m);
    }
    setRule(t, "all", [{ question: m.key, values: [option] }]); delete t.show_when_suggested;
    markDirty(); route();
  },
  "sw-accept"(el) { const m = S.reg[+el.dataset.o]; delete m.show_when_suggested; m.edited = true; markDirty(); route(); },
  "sw-reject"(el) {
    const m = S.reg[+el.dataset.o]; m.show_when_rejected = firstQ(m);
    delete m.show_when; delete m.show_when_suggested; m.edited = true; markDirty(); route();
  },
  "sw-del"(el) {
    const m = S.reg[+el.dataset.o]; const conds = condsOf(m).filter((_, i) => i !== +el.dataset.i);
    setRule(m, matchOf(m), conds); delete m.show_when_suggested; m.edited = true;
    markDirty(); route();
  },
  "main-rename"(el) {
    const m = S.reg[+el.dataset.o]; const key = promptKey(m.key, m.key);
    if (!key || key === m.key) return;
    for (const p of platforms()) for (const q of p.questions) {
      q.src = q.src.map((s) => (s === m.key ? key : s));
      if (q.list) { if (q.list.key === m.key) q.list.key = key; if (q.list.items) q.list.items = q.list.items.map((k) => (k === m.key ? key : k)); }
    }
    for (const x of mains()) {
      if (x.parent === m.key) x.parent = key;
      for (const e of x.card?.questions || []) if (e.key === m.key) e.key = key;
      if (x.card?.name_from) x.card.name_from = x.card.name_from.map((k) => (k === m.key ? key : k));
      if (x.link_by === m.key) x.link_by = key;
      if (x.like === m.key) x.like = key;
      for (const c of condsOf(x)) if (c.question === m.key) c.question = key;
    }
    const at = placeOf(m.key); if (at) at.e.key = key;
    m.key = key; refreshDatalists(); markDirty(); location.hash = `#/main/${encodeURIComponent(key)}`;
  },
  "main-delete"(el) {
    const m = S.reg[+el.dataset.o];
    const kids = childrenOf(m.key);
    const likes = listOf(m.key) ? [`${listOf(m.key).key} (entry question)`] : [];
    if (!confirm(`Delete MAIN question “${m.key}”?${kids.length ? `\nIts narrower questions (${kids.map((x) => x.key).join(", ")}) move up to ${m.parent || "no parent"}.` : ""}${likes.length ? `\nIt is removed from the entry questions of ${likes.join(", ")}.` : ""}`)) return;
    for (const x of kids) x.parent = m.parent || "";
    const lst = listOf(m.key); if (lst) removeItem(lst, m.key);
    for (const p of platforms()) for (const q of p.questions) if (q.list?.key === m.key) delete q.list;
    for (const x of usersOf(m.key)) setRule(x, matchOf(x), condsOf(x).filter((c) => c.question !== m.key));
    unplace(m.key);
    mains().splice(mains().indexOf(m), 1); refreshDatalists(); markDirty(); location.hash = "#/main";
  },
  // a platform question's items of a list; data-p is set in a platform row (re-render the row), else the view
  "fld-toggle"(el) {
    const q = S.reg[+el.dataset.o]; const k = el.dataset.k; const fk = el.dataset.fk;
    if (!listQ(q, k)) q.list = { key: k, items: null, mode: "joined" };
    const cur = new Set(q.list.items || []);
    cur.has(fk) ? cur.delete(fk) : cur.add(fk);
    q.list.items = itemFields(k).map((f) => f.key).filter((x) => cur.has(x)); // keep the card's order
    delete q.list.suggested; touch(q); markDirty();
    if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route();
  },
  "list-none"(el) {
    const q = S.reg[+el.dataset.o]; const l = listQ(q, el.dataset.k); if (!l) return;
    l.items = l.items && !l.items.length ? null : []; delete l.suggested; touch(q); markDirty();
    if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route();
  },
  "list-mode"(el) {
    const q = S.reg[+el.dataset.o]; const l = listQ(q, el.dataset.k); if (!l) return;
    l.mode = el.dataset.mode; touch(q); markDirty();
    if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route();
  },
  "it-move"(el) {
    const m = S.reg[+el.dataset.o]; const i = +el.dataset.i; const j = i + +el.dataset.dir; const it = m.card.questions;
    if (j < 0 || j >= it.length) return; [it[i], it[j]] = [it[j], it[i]];
    sortChosen(m); m.edited = true; markDirty(); route();
  },
  "it-del"(el) {
    const m = S.reg[+el.dataset.o]; const k = m.card.questions[+el.dataset.i].key;
    const users = platforms().flatMap((p) => p.questions.filter((q) => (chosenFields(q, m.key) || []).includes(k)).map((q) => `${p.name} ${q.key}`));
    if (!confirm(`Remove ${k} from the card of ${m.key}? The question stays (outside the wizard until you place it).${users.length ? `\nIt is also removed from ${users.join(", ")}.` : ""}`)) return;
    removeItem(m, k); m.edited = true; markDirty(); route();
  },
  "card-name"(el) {
    const m = S.reg[+el.dataset.o]; const k = el.dataset.k; const nf = new Set(m.card.name_from || []);
    nf.has(k) ? nf.delete(k) : nf.add(k);
    m.card.name_from = listItems(m).filter((x) => nf.has(x)); m.edited = true; markDirty(); route();
  },
  "it-nav"(el) { location.hash = `#/main/${encodeURIComponent(el.dataset.k)}`; },
  "fields-accept"(el) { const q = S.reg[+el.dataset.o]; if (q.list) delete q.list.suggested; markDirty(); if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route(); },
  "accept-flag"(el) { S.reg[+el.dataset.o][el.dataset.flag] = false; markDirty(); route(); },
  "cl-add"(el) {
    const m = S.reg[+el.dataset.o]; const id = $("#cl-add").value; if (!id) return;
    m.checklist = [...(m.checklist || []), id]; m.checklist_suggested = false; markDirty(); route();
  },
  "cl-del"(el) { const m = S.reg[+el.dataset.o]; m.checklist.splice(+el.dataset.i, 1); m.checklist_suggested = false; markDirty(); route(); },
  "orda-accept"(el) { S.reg[+el.dataset.o].suggested = false; markDirty(); route(); },
  "orda-step"(el) {
    const o = S.reg[+el.dataset.o]; const curie = $("#orda-step").value.trim();
    if (!curie) return;
    o.path = (o.path ? `${o.path}/` : "") + (el.dataset.inverse ? "^" : "") + curie;
    o.suggested = false; markDirty(); route();
  },
  "orda-step-back"(el) {
    const o = S.reg[+el.dataset.o]; o.path = o.path.split("/").slice(0, -1).join("/");
    o.suggested = false; markDirty(); route();
  },
  "op-new"() {
    const key = (prompt("Operation key (e.g. make-fullname):") || "").trim();
    if (!key) return;
    if (ops().some((o) => o.key === key)) { alert("Exists already."); return; }
    ops().push({ key, description: "", inputs: [], platforms: [], implemented: isImplemented(key) }); markDirty(); route();
  },
  "op-rename"(el) {
    const o = S.reg[+el.dataset.o];
    const key = (prompt("New operation key:", o.key) || "").trim();
    if (!key || key === o.key) return;
    if (ops().some((x) => x.key === key)) { alert(`“${key}” exists already.`); return; }
    if (isImplemented(o.key) && !confirm(`idat implements “${o.key}” under this key (validation/operator.py). After renaming, operator.py must use “${key}” too. Rename anyway?`)) return;
    for (const p of platforms()) for (const q of p.questions) if (q.operation === o.key) { q.operation = key; touch(q); }
    o.aliases = [...new Set([...(o.aliases || []), o.key])].filter((a) => a !== key);
    o.key = key; o.implemented = isImplemented(key); markDirty(); route();
  },
  "op-in-add"(el) {
    const o = S.reg[+el.dataset.o];
    const key = (prompt("Input name, e.g. start, end, parts:") || "").trim(); if (!key) return;
    o.inputs = [...(o.inputs || []).map((x) => ({ ...x, many: false })), { key, label: "", many: false }]; markDirty(); route();
  },
  "op-in-del"(el) { const o = S.reg[+el.dataset.o]; o.inputs.splice(+el.dataset.i, 1); markDirty(); route(); },
  "op-pl-del"(el) { const o = S.reg[+el.dataset.o]; o.platforms.splice(+el.dataset.i, 1); markDirty(); route(); },
  "op-delete"(el) { const o = S.reg[+el.dataset.o]; if (!confirm(`Delete operation “${o.key}”?`)) return; ops().splice(ops().indexOf(o), 1); markDirty(); route(); },
  "goto-res"(el, ev) { ev.preventDefault(); S.f.pRes = el.dataset.res; location.hash = el.getAttribute("href"); },
};

function onFilter(el) {
  const k = el.dataset.filter;
  S.f[k] = el.type === "checkbox" ? el.checked : el.value;
  if (["pSearch", "pRes", "pTodo"].includes(k)) {
    const list = $("#qlist"); const p = S.reg[+list.dataset.p]; list.innerHTML = qlistHtml(p); return;
  }
  if (k === "mSearch") { const pos = el.selectionStart; route(); const i = $('[data-filter="mSearch"]'); i.focus(); i.setSelectionRange(pos, pos); }
}

function bind() {
  const root = app();
  root.addEventListener("input", (ev) => {
    const el = ev.target;
    if (el.dataset.filter && el.type !== "checkbox" && el.tagName !== "SELECT") onFilter(el);
    else if (el.dataset.f && el.tagName !== "SELECT" && el.type !== "checkbox" && !el.dataset.rerender) onField(el);
  });
  root.addEventListener("change", (ev) => {
    const el = ev.target;
    if (el.dataset.a === "ec-filter") { S.ecFilter = el.value; S.hash = null; route(); }
    else if (el.dataset.filter && (el.type === "checkbox" || el.tagName === "SELECT")) onFilter(el);
    else if (el.dataset.f && (el.tagName === "SELECT" || el.type === "checkbox" || el.dataset.rerender)) onField(el);
    else if (el.dataset.aInput === "op-pl-add" && el.value) {
      const o = S.reg[+el.dataset.o]; o.platforms = [...(o.platforms || []), el.value]; markDirty(); route();
    }
    else if (el.dataset.aInput === "rule") {
      const owner = S.reg[+el.dataset.o]; const field = el.dataset.field; const rule = el.dataset.rule;
      const r = { ...(owner[field] || {}) };
      if (rule === "file_types") { const t = el.value.split(/[\s,;]+/).map((x) => x.replace(/^\./, "").toLowerCase()).filter(Boolean); if (t.length) r.file_types = [...new Set(t)]; else delete r.file_types; }
      else if (rule === "format") { if (el.value) r.format = el.value; else delete r.format; }
      else { const n = parseInt(el.value, 10); if (Number.isInteger(n) && n >= 0) r[rule] = n; else delete r[rule]; }
      if (hasRules(r)) owner[field] = r; else delete owner[field];
      if (field === "constraints") { owner.constraints_suggested = false; touch(owner); }
      markDirty();
      if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], owner); else route();
    }
    else if (el.dataset.aInput === "cond") {
      const c = S.reg[+el.dataset.o]; const q = S.reg[+el.dataset.q]; const f = el.dataset.cf;
      if (f === "operator") { c.value = condValueFor(el.value, c.value); c.operator = el.value; }
      else if (f === "question_id") c.question_id = el.value;
      else c.value = condList(c.operator) ? condValueFor(c.operator, el.value) : el.value;
      touch(q); markDirty();
      if (f !== "value" || el.tagName === "SELECT") rerenderRow(S.reg[+el.dataset.p], q);
    }
    else if (["vmap", "vmap-add", "set-value"].includes(el.dataset.aInput)) {
      const q = S.reg[+el.dataset.o];
      if (el.dataset.aInput === "set-value") { const v = el.value.trim(); if (v) q.value = v; else delete q.value; }
      else if (el.dataset.aInput === "vmap-add") {
        // shown as a row until it gets a translation (only translations are stored)
        const k = el.value.trim(); if (!k || k === VM_ANY) return;
        VM_ADDED.set(q, new Set([...(VM_ADDED.get(q) || []), k]));
      }
      else {
        const vm = { ...(q.value_map || {}) }; const k = el.dataset.k;
        if (el.value === "\u0001" || (el.tagName !== "SELECT" && !el.value.trim())) delete vm[k]; else vm[k] = el.tagName === "SELECT" ? el.value : el.value.trim();
        if (Object.keys(vm).length) q.value_map = vm; else delete q.value_map;
      }
      touch(q); markDirty();
      if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route();
    }
    else if (el.dataset.aInput === "wh") {
      const q = S.reg[+el.dataset.o]; const v = el.value.trim();
      const wh = { ...(q.when_hidden || {}) }; if (v) wh[el.dataset.k] = v; else delete wh[el.dataset.k];
      if (Object.keys(wh).length) q.when_hidden = wh; else delete q.when_hidden;
      touch(q); markDirty();
      if (el.dataset.p) rerenderRow(S.reg[+el.dataset.p], q); else route();
    }
    else if (el.dataset.aInput === "opts-from") {
      const m = S.reg[+el.dataset.o];
      if (el.value === "platform") { m.options_from = "platform"; m.granularity = "platform-specific"; } else delete m.options_from;
      m.edited = true; markDirty(); route();
    }
    else if (["sw-question", "sw-add", "sw-value", "sw-match"].includes(el.dataset.aInput)) {
      const m = S.reg[+el.dataset.o]; const kind = el.dataset.aInput; const i = +el.dataset.i;
      const conds = condsOf(m).map((c) => ({ question: c.question, values: [...(c.values || [])] }));
      let match = matchOf(m);
      if (kind === "sw-add" || kind === "sw-question") {
        const q = mainByKey(el.value); if (!q) return;
        const c = { question: q.key, values: defaultValues(m, q) };
        if (kind === "sw-add") conds.push(c); else conds[i] = c;
      } else if (kind === "sw-value") {
        const q = mainByKey(conds[i].question); const values = new Set(conds[i].values);
        if (el.checked) values.add(el.value); else values.delete(el.value);
        conds[i].values = [...(q ? mainOptions(q).filter((x) => values.has(x)) : []), ...[...values].filter((x) => !q || !mainOptions(q).includes(x))];
      } else match = el.value;
      setRule(m, match, conds); delete m.show_when_suggested; m.edited = true;
      markDirty(); route();
    }
    else if (el.dataset.aInput === "grp-q-group") {
      const m = mainByKey(el.dataset.k); if (!m || el.value === m.category) return;
      placeInGroup(m, el.value); markDirty(); route();
    }
    else if (el.dataset.aInput === "pf-key") {
      const f = S.reg[+el.dataset.o]; const key = el.value.trim(); const old = fieldId(f);
      if (!/^[a-z][a-z0-9_]*$/.test(key) || profileFields().some((x) => x !== f && x.scope === f.scope && x.key === key)) {
        alert(`“${key}” is not a valid key (lowercase, digits, underscores) or exists already.`); el.value = f.key; return;
      }
      f.key = key; for (const m of prefillUsers(old)) m.prefill = fieldId(f);
      for (const x of profileFields()) if (x.same_as === old) x.same_as = fieldId(f);
      markDirty(); route();
    }
    else if (el.dataset.aInput === "svc-question") {
      const p = S.reg[+el.dataset.p]; if (el.value) p.service_question = el.value; else delete p.service_question;
      markDirty(); route();
    }
    else if (el.dataset.aInput === "svc-key") {
      const p = S.reg[+el.dataset.p]; const v = svcOf(p)[+el.dataset.i]; const key = el.value.trim();
      if (!/^[a-z][a-z0-9-]*$/.test(key) || platforms().some((x) => svcOf(x).some((y) => y !== v && y.key === key))) {
        alert(`“${key}” is not a valid key (lowercase, digits, hyphens) or exists already.`); el.value = v.key; return;
      }
      for (const q of p.questions) if (q.services) q.services = q.services.map((k) => (k === v.key ? key : k));
      v.key = key; markDirty(); route();
    }
    else if (el.dataset.aInput === "fl-q-width") {
      const at = placeOf(el.dataset.k); if (!at) return;
      if (el.value === "full" || !(el.value in WIDTHS)) delete at.e.width; else at.e.width = el.value;
      markDirty(); route();
    }
    // move a question to the last page of a section ("" = out of the wizard)
    else if (el.dataset.aInput === "fl-q-step") {
      const at = placeOf(el.dataset.k); const st = stepByKey(el.value);
      if (at && st === at.st) return;
      if (st) { placeOn(el.dataset.k, st.pages[st.pages.length - 1]); S.opened.add(`fl-${st.key}`); } else unplace(el.dataset.k);
      markDirty(); route();
    }
    else if (el.dataset.aInput === "fl-q-add" && el.value) {
      const m = mainByKey(el.value.split(" — ")[0].trim()); const st = stepByKey(el.dataset.key);
      if (!m || !st) { alert(`No MAIN question “${el.value}”.`); el.value = ""; return; }
      if (placeOf(m.key)?.st === st) { alert(`“${m.key}” is already in this step.`); el.value = ""; return; }
      placeOn(m.key, st.pages[st.pages.length - 1]); markDirty(); route();
      const again = document.querySelector(`[data-a-input="fl-q-add"][data-key="${CSS.escape(st.key)}"]`); if (again) again.focus();
    }
    else if (el.dataset.aInput === "grp-q-add" && el.value) {
      const m = mainByKey(el.value.split(" — ")[0].trim()); const key = el.dataset.key;
      if (!m) { alert(`No MAIN question “${el.value}”.`); el.value = ""; return; }
      if (m.category === key) { alert(`“${m.key}” is already in this group.`); el.value = ""; return; }
      placeInGroup(m, key); markDirty(); route();
      const again = document.querySelector(`[data-a-input="grp-q-add"][data-key="${CSS.escape(key)}"]`); if (again) again.focus();
    }
    else if (el.dataset.aInput === "list-count") {
      // a platform question's (q.list) or a card's min/max entries; empty = no limit
      const obj = S.reg[+el.dataset.o]; const f = el.dataset.f; const n = parseInt(el.value, 10);
      const lo = f === "min" ? 0 : 1;
      const isCard = "questions" in obj; // a card keeps min 0 / max null; q.list drops the key
      if (n >= lo) obj[f] = n; else if (isCard) obj[f] = f === "min" ? 0 : null; else delete obj[f];
      if (el.dataset.q) touch(S.reg[+el.dataset.q]);
      markDirty();
    }
    else if (el.dataset.aInput === "card-width") {
      const m = S.reg[+el.dataset.o]; const e = m.card.questions.find((x) => x.key === el.dataset.k);
      if (e) { e.width = el.value; m.edited = true; markDirty(); route(); }
    }
    else if (el.dataset.aInput === "consent-pass-add" && el.value) {
      const q = S.reg[+el.dataset.o]; const c = q.consents[+el.dataset.c];
      c.passages = [...new Set([...(c.passages || []), el.value])]; markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
    }
    else if (el.dataset.aInput === "consent-doc-add" && el.value) {
      const q = S.reg[+el.dataset.o]; const id = el.value.trim();
      if (!docById(id)) { alert(`No legal document “${id}”. Add it under Legal first.`); el.value = ""; return; }
      const c = q.consents[+el.dataset.c]; c.docs = [...new Set([...(c.docs || []), id])];
      markDirty(); rerenderRow(S.reg[+el.dataset.p], q);
    }
    else if (el.dataset.aInput === "doc-id") {
      const d = S.reg[+el.dataset.o]; const id = el.value.trim();
      if (!id || (id !== d.id && docById(id))) { alert(`“${id}” is empty or already used.`); el.value = d.id; return; }
      for (const p of platforms()) for (const q of p.questions) for (const c of q.consents || []) c.docs = (c.docs || []).map((x) => (x === d.id ? id : x));
      d.id = id; markDirty(); refreshDatalists(); route();
    }
    else if (el.dataset.a === "review") actions.review(el);
  });
  root.addEventListener("keydown", (ev) => {
    if (ev.target.dataset?.mdTarget && (ev.ctrlKey || ev.metaKey) && !ev.shiftKey && !ev.altKey && ["b", "i"].includes(ev.key.toLowerCase())) {
      ev.preventDefault(); applyMd(ev.target, ev.key.toLowerCase() === "b" ? "bold" : "italic"); return;
    }
    if (SUGGEST_INPUTS.has(ev.target.dataset.aInput)) suggestKey(ev);
  });
  root.addEventListener("input", (ev) => { if (SUGGEST_INPUTS.has(ev.target.dataset.aInput)) { SG.active = -1; openSuggest(ev.target); } });
  root.addEventListener("focusin", (ev) => { if (SUGGEST_INPUTS.has(ev.target.dataset.aInput)) { SG.active = -1; openSuggest(ev.target); } });
  root.addEventListener("focusout", (ev) => { if (SUGGEST_INPUTS.has(ev.target.dataset.aInput)) closeSuggest(ev.target); });
  // mousedown, not click: picking must happen before the input loses focus
  root.addEventListener("mousedown", (ev) => {
    const li = ev.target.closest(".suggest li[data-key]"); if (!li) return;
    ev.preventDefault();
    const input = li.closest(".suggest-wrap").querySelector("input"); input.value = li.dataset.key; pickSuggestion(input);
  });
  // collapsible MAIN sections: remember which are closed (toggle does not bubble: capture)
  root.addEventListener("toggle", (ev) => {
    const po = ev.target.dataset?.partsO;
    if (po) {
      const q = S.reg[+po]; const r = ev.target.dataset.partsRoot; if (!q) return;
      if (!OPEN_PARTS.has(q)) OPEN_PARTS.set(q, new Set());
      ev.target.open ? OPEN_PARTS.get(q).add(r) : OPEN_PARTS.get(q).delete(r);
      return;
    }
    const gid = ev.target.dataset?.openSection;
    if (gid) { ev.target.open ? S.opened.add(gid) : S.opened.delete(gid); store.set("localStorage", "mapper.opened", [...S.opened]); return; }
    const id = ev.target.dataset?.section; if (!id) return;
    ev.target.open ? S.closed.delete(id) : S.closed.add(id);
    store.set("localStorage", "mapper.closed", [...S.closed]);
  }, true);
  let scrollTimer = null;
  const queueSave = () => { clearTimeout(scrollTimer); scrollTimer = setTimeout(saveScroll, 200); };
  root.addEventListener("scroll", queueSave, true);
  window.addEventListener("scroll", queueSave);
  window.addEventListener("pagehide", saveScroll);
  // Drag and drop (⠿). Wizard flow: a question before or after another one, or onto a page. Groups: a question
  // within its group or into another one (main_questions order), and whole groups by their heading.
  // ↑ ↓ and the selects stay for the keyboard.
  let drag = null; // {key} a MAIN question, or {group} a group
  const clearDrop = () => document.querySelectorAll(".drop-before, .drop-after, .drop-into").forEach((x) => x.classList.remove("drop-before", "drop-after", "drop-into"));
  const half = (ev, el) => { const r = el.getBoundingClientRect(); return ev.clientY > r.top + r.height / 2; };
  const dropAt = (ev) => {
    if (drag?.group) {
      const card = ev.target.closest?.("[data-drop-group-card]");
      if (!card || card.dataset.dropGroupCard === drag.group) return null;
      const head = card.querySelector("summary"); return { card, mark: head, after: half(ev, head) };
    }
    const block = ev.target.closest?.("[data-drop-page], [data-drop-group]"); if (!block) return null;
    const row = ev.target.closest("[data-drag-k]");
    if (row && block.contains(row) && row.dataset.dragK !== drag.key) return { block, row, mark: row, after: half(ev, row) };
    return { block, row: null, mark: block, into: true };
  };
  root.addEventListener("dragstart", (ev) => {
    const g = ev.target.closest?.("[data-drag-group]"); const li = ev.target.closest?.("[data-drag-k]");
    if (g) drag = { group: g.dataset.dragGroup }; else if (li) drag = { key: li.dataset.dragK }; else return;
    ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", drag.group || drag.key);
    (g ? g.closest("details") : li).classList.add("dragging");
  });
  root.addEventListener("dragend", () => { drag = null; clearDrop(); document.querySelectorAll(".dragging").forEach((x) => x.classList.remove("dragging")); });
  root.addEventListener("dragover", (ev) => {
    if (!drag) return; const t = dropAt(ev); clearDrop(); if (!t) return;
    ev.preventDefault(); ev.dataTransfer.dropEffect = "move";
    t.mark.classList.add(t.into ? "drop-into" : t.after ? "drop-after" : "drop-before");
  });
  root.addEventListener("drop", (ev) => {
    if (!drag) return; const t = dropAt(ev); clearDrop(); if (!t) return;
    ev.preventDefault(); const d = drag; drag = null;
    if (d.group) { // reorder the groups
      const cats = S.data.categories; const c = catByKey(d.group); cats.splice(cats.indexOf(c), 1);
      cats.splice(cats.indexOf(catByKey(t.card.dataset.dropGroupCard)) + (t.after ? 1 : 0), 0, c);
      markDirty(); route(); return;
    }
    if (t.block.dataset.dropGroup !== undefined) { // a MAIN question in the Groups view
      const m = mainByKey(d.key); const key = t.block.dataset.dropGroup; if (!m) return;
      if (!t.row) { if (m.category !== key) { placeInGroup(m, key); markDirty(); route(); } return; }
      const all = mains(); all.splice(all.indexOf(m), 1);
      all.splice(all.indexOf(mainByKey(t.row.dataset.dragK)) + (t.after ? 1 : 0), 0, m);
      if (m.category !== key) m.category = key;
      m.edited = true; markDirty(); route(); return;
    }
    const st = stepByKey(t.block.dataset.dropStep); const pg = st && st.pages[+t.block.dataset.dropPage]; if (!pg) return;
    let i = t.row ? pg.questions.findIndex((e) => e.key === t.row.dataset.dragK) + (t.after ? 1 : 0) : pg.questions.length;
    const old = placeOf(d.key); if (old && old.pg === pg && old.i < i) i--; // placeOn takes it out first
    if (old && old.pg === pg && old.i === i) return;
    placeOn(d.key, pg, i); S.opened.add(`fl-${st.key}`); markDirty(); route();
  });
  root.addEventListener("click", (ev) => {
    const el = ev.target.closest("[data-a]");
    if (el && el.closest("summary")) ev.preventDefault(); // a button in a section heading must not fold it
    if (!el || el.dataset.a === "review") return;
    const fn = actions[el.dataset.a];
    if (fn) fn(el, ev);
  });
  const w = $("#with404"); w.checked = S.with404;
  w.addEventListener("change", () => {
    S.with404 = w.checked; store.set("localStorage", "mapper.with404", S.with404);
    updateIssueCount(); S.hash = null; route();
  });
  $("#save").addEventListener("click", save);
  $("#export").addEventListener("click", runExport);
  window.addEventListener("keydown", (ev) => { if ((ev.ctrlKey || ev.metaKey) && ev.key === "s") { ev.preventDefault(); if (S.dirty) save(); } });
  window.addEventListener("beforeunload", (ev) => { if (S.dirty) { ev.preventDefault(); ev.returnValue = ""; } });
  window.addEventListener("hashchange", route);
}

function refreshDatalists() {
  // every legal and Commission document, for the "doc" field of help tips and cards (created here, not in index.html)
  let dl = $("#doc-ids");
  if (!dl) { dl = document.createElement("datalist"); dl.id = "doc-ids"; document.body.append(dl); }
  dl.innerHTML = [...legalDocs(), ...ecDocs()].map((d) => `<option value="${esc(d.id)}" label="${esc(d.title || d.id)}"></option>`).join("");
  $("#legal-doc-ids").innerHTML = legalDocs().map((d) => `<option value="${esc(d.id)}" label="${esc(d.title)}"></option>`).join("");
  $("#main-keys").innerHTML = mains().map((m) => `<option value="${esc(m.key)}" label="${esc(`${m.key} — ${m.text}`)}"></option>`).join("");
}

async function init() {
  bind();
  const res = await fetch("/api/data");
  if (!res.ok) { app().innerHTML = `<p class="err-text pad">Could not load data (${res.status}).</p>`; return; }
  const body = await res.json();
  S.data = body.data; S.mtime = body.mtime; S.file = body.file; S.enums = body.enums;
  // an older server process does not send these yet
  S.enums.consent_kinds ||= ["declaration", "agreement", "acknowledgement", "consent", "commitment", "certification", "marketing"];
  S.enums.document_kinds ||= ["terms", "policy", "privacy", "agreement", "certification", "documentation", "pricing", "other"];
  S.enums.document_statuses ||= ["found", "unconfirmed", "not-found"];
  // profile fields (prefill sources): a file without them starts from the server's defaults
  if (!Array.isArray(S.data.profile_fields)) S.data.profile_fields = structuredClone(S.enums.default_profile_fields || []);
  refreshCategories();
  if (!body.enums.category_labels) setTimeout(() => setStatus("Restart the editor server to load the current category labels", "error"), 0);
  S.implemented = body.implemented_operations;
  S.live = body.live || null;  // formwatch_sync.py findings (mappings/live/live.json)
  S.legalHistory = body.legal_history || {};  // versions of the legal documents (mappings/legal/history)
  S.passageStatus = body.passage_status || {};
  refreshPassageList();  // legal.js
  S.orda = body.orda.terms || []; S.ordaVersion = body.orda.version || "";
  S.ordaByIri = new Map(S.orda.flatMap((t) => [[t.iri, t], [t.curie, t]]));
  for (const o of ops()) o.implemented = isImplemented(o.key);
  refreshDatalists();
  $("#icon-names").innerHTML = (S.enums.icons || []).map((n) => `<option value="${esc(n)}"></option>`).join("");
  $("#orda-terms").innerHTML = S.orda.filter((t) => t.kind !== "annotation-property" && !t.deprecated)
    .map((t) => `<option value="${esc(t.curie)}" label="${esc(`${t.label || ""} (${t.kind}${t.proposed ? ", proposed" : ""})`)}"></option>`).join("");
  setStatus(`Loaded ${S.file}`);
  updateIssueCount();
  route();
}
init();
