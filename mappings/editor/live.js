/* Live forms page: formwatch runs (progress, start, stop), captures, versions and their differences against the
   mapping. Loaded after app.js and uses its helpers (S, $, esc, app, showDialog, setStatus, markDirty …).
   formwatch (a separate repo, ../formwatch) does the capturing; serve.py reads its data/ directory. */
"use strict";

const LV = { fw: null, prog: null, timer: null, wasRunning: false, finished: false, logOpen: false,
  open: new Set(), diffs: {}, changeFilter: "" };
const LV_DONE = new Set(["ok", "no_fields", "login_required", "blocked", "error", "failed", "stopped", "skipped", "interrupted"]);
const LV_TONE = { ok: "success", running: "info", login_required: "warning", blocked: "warning", no_fields: "warning",
  stopped: "warning", interrupted: "warning", error: "danger", failed: "danger" };
const LV_STEP = { "+": "new fields appeared", "=": "nothing new", "!": "failed" };
const LV_KINDS = { new: "new", missing: "missing", text: "wording", required: "required", type: "type", options: "options",
  limit: "limit", condition: "condition" };

async function liveFetch(url, opts) {
  const res = await fetch(url, opts);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `${res.status} ${res.statusText}`);
  return body;
}
const livePost = (url, body = {}) => liveFetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const onLivePage = () => location.hash.startsWith("#/live");
const lvDur = (s) => (s == null ? "" : s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.round((s % 3600) / 60)}m` : s >= 60 ? `${Math.floor(s / 60)}m ${Math.round(s % 60)}s` : `${Math.round(s)}s`);
const lvDay = (iso) => (iso || "").replace("T", " ").slice(0, 16);
const lvBadge = (state) => `<span class="badge ${LV_TONE[state] || ""} ${state === "running" ? "lv-pulse" : ""}">${esc((state || "?").replace(/_/g, " "))}</span>`;
const lvSecs = (a, b) => Math.max(0, ((b ? new Date(b) : new Date()) - new Date(a)) / 1000);

/* ---------- page ---------- */
function renderLive() {
  app().innerHTML = `
    <div class="toolbar"><h1 class="grow">Live forms</h1><span id="live-meta" class="small muted"></span>
      <button class="btn" data-live="run-dialog">Run…</button>
      <button class="btn btn-danger" data-live="stop" id="live-stop" disabled>Stop</button>
      <button class="btn" data-live="sync" title="Compare the latest captures with the mapping (formwatch_sync.py): updates Issues and mappings/live/">Sync with mapper</button></div>
    <p class="small muted">formwatch opens each platform's form in a signed-in browser, records every field, tries the answers of choice
      questions to find conditional fields, and never submits. Sign-ins are made by hand: <code>python3 formwatch.py setup</code> in the formwatch folder.
      Runs started here or elsewhere (terminal, cron) show their progress here.</p>
    <section id="live-progress" class="card lv-card" aria-live="polite"></section>
    <h2>Platforms</h2><div id="live-status"><p class="muted small">Loading…</p></div>
    <h2>Recent changes</h2><div id="live-changes"></div>`;
  loadLive();
}

async function loadLive() {
  try {
    LV.fw = await liveFetch("/api/live");
  } catch (e) {
    if (onLivePage()) $("#live-status").innerHTML = `<p class="err-text">Could not read formwatch: ${esc(e.message)}. Restart the editor server if it is older than this page.</p>`;
    return;
  }
  LV.prog = { progress: LV.fw.progress, running: LV.fw.running, log: LV.fw.log };
  LV.wasRunning = LV.prog.running.length > 0;
  if (!onLivePage()) return;
  drawLiveAll();
  scheduleLivePoll();
}
function drawLiveAll() { drawLiveProgress(); drawLiveStatus(); drawLiveChanges(); }

/* ---------- progress ---------- */
function drawLiveProgress() {
  const el = $("#live-progress");
  if (!el || !LV.prog) return;
  const P = LV.prog.progress; const running = LV.prog.running.length > 0;
  $("#live-stop").disabled = !running;
  if (!LV.fw.installed) { el.innerHTML = `<div class="card-body"><p class="err-text">formwatch is not installed in ${esc(LV.fw.root)} (no .venv). Start the editor with --formwatch DIR.</p></div>`; return; }
  if (!P) {
    el.innerHTML = `<div class="card-body"><p class="muted">${running ? `A formwatch process is running (pid ${LV.prog.running.join(", ")}) but writes no progress: it was started by an older formwatch.` : "No run recorded yet. Start one with Run…"}</p></div>`;
    return;
  }
  const rows = P.platforms;
  const done = rows.filter((e) => LV_DONE.has(e.state)).length;
  const elapsed = lvSecs(P.started, P.finished);
  let left = 0;
  for (const e of rows) {
    const typical = e.last_duration_s ?? 60;
    if (e.state === "queued") left += typical;
    else if (e.state === "running") left += Math.max(0, typical - lvSecs(e.started));
  }
  const pct = rows.length ? Math.round((100 * done) / rows.length) : 0;
  const head = P.state === "running"
    ? `Run ${esc(P.run_id)}: ${done} of ${rows.length} done · ${lvDur(elapsed)} so far${left ? ` · about ${lvDur(left)} left` : ""}`
    : `Last run ${esc(P.run_id)} ${lvBadge(P.state)} · ${done} of ${rows.length} · ${lvDur(elapsed)} · finished ${esc(lvDay(P.finished))}`;
  const finishedNote = LV.finished ? `<div class="lv-note">The run has finished. <button class="btn btn-small btn-primary" data-live="sync">Sync now</button> to compare the captures with the mapping.</div>` : "";
  el.innerHTML = `<div class="card-body">
    <div class="lv-head"><strong>${head}</strong>${P.args?.sessions_only ? ` <span class="badge">sign-in check only</span>` : ""}</div>
    <div class="lv-bar lv-bar-big" role="progressbar" aria-label="Platforms done" aria-valuemin="0" aria-valuemax="${rows.length}" aria-valuenow="${done}"><span style="width:${pct}%"></span></div>
    ${finishedNote}
    <div class="lv-rows">${rows.map(lvRow).join("")}</div>
    <details id="lv-log" ${LV.logOpen ? "open" : ""}><summary class="small">Log (last ${LV.prog.log.length} lines of data/run.log)</summary>
      <pre class="lv-log">${esc(LV.prog.log.join("\n"))}</pre></details></div>`;
  const log = $("#lv-log");
  log.addEventListener("toggle", () => { LV.logOpen = log.open; });
  const pre = log.querySelector("pre"); pre.scrollTop = pre.scrollHeight;
}

function lvRow(e) {
  const n = e.branches || 0;
  const denom = Math.max(e.planned || 0, n, 1);
  const budget = e.budget && e.budget < denom ? `<i class="lv-budget" style="left:${(100 * e.budget) / denom}%" title="branch budget (max_branches ${e.budget})"></i>` : "";
  const fill = LV_DONE.has(e.state) ? 100 : Math.round((100 * n) / denom);
  const what = e.state === "queued" ? (e.kind === "page" ? "info page" : "form")
    : e.kind === "documents" ? `${n}/${e.planned || 0} documents` : e.kind === "page" ? "info page"
    : `${n}${e.planned ? `/${e.planned}+` : ""} answers tried · ${e.fields ?? 0} fields`;
  const time = e.state === "running" ? lvDur(lvSecs(e.started)) : lvDur(e.duration_s);
  const strip = (e.strip || []).map(([i, o, s, c]) => `<i class="lv-cell lv-${o === "+" ? "plus" : o === "!" ? "fail" : "same"}" title="${esc(`#${i} ${c} — ${LV_STEP[o]} (${s}s)`)}"></i>`).join("");
  return `<div class="lv-row lv-${esc(e.state)}">
    <div class="lv-name">${lvBadge(e.state)} <span>${esc(e.name || e.id)}</span></div>
    <div class="lv-bar" title="${esc(what)}">${budget}<span style="width:${fill}%"></span></div>
    <div class="small muted lv-what">${esc(what)}${time ? ` · ${time}` : ""}${e.last_duration_s && e.state === "queued" ? ` · usually ${lvDur(e.last_duration_s)}` : ""}${e.detail ? ` · ${esc(e.detail.slice(0, 120))}` : ""}</div>
    ${e.current ? `<div class="small lv-current" title="${esc(e.current)}">trying: ${esc(e.current)}</div>` : ""}
    ${strip ? `<div class="lv-strip" aria-label="Answers tried: green new fields, grey nothing new, red failed">${strip}</div>` : ""}
  </div>`;
}

/* ---------- status per platform ---------- */
function drawLiveStatus() {
  const el = $("#live-status");
  if (!el || !LV.fw) return;
  const fw = LV.fw; const sync = fw.sync?.platforms || {};
  const hist = fw.history?.platforms || {};
  const byMapper = new Map();
  for (const f of fw.platforms) {
    if (!byMapper.has(f.mapper_slug)) byMapper.set(f.mapper_slug, []);
    byMapper.get(f.mapper_slug).push(f);
  }
  const slugs = new Set(shownPlatforms().map((p) => p.slug));
  const rows = shownPlatforms().map((p) => {
    const watched = byMapper.get(p.slug) || [];
    const forms = watched.filter((f) => f.kind === "form"); const infos = watched.filter((f) => f.kind === "page");
    const form = forms[0]; const snap = form && fw.snapshots[form.id];
    const versions = form ? hist[form.id] || [] : [];
    const newest = versions[versions.length - 1];
    const rv = p.live_reviewed;
    const changedSinceReview = newest && rv && rv.sha !== newest.sha;
    const s = sync[p.slug];
    const counts = {};
    for (const i of s?.items || []) if (LV_KINDS[i.kind]) counts[i.kind] = (counts[i.kind] || 0) + 1;
    const matched = s ? Object.keys(s.matches || {}).length : null;
    const formCell = !form ? `<span class="muted">${p.form_url ? "not watched" : "no form"}</span>`
      : !snap ? `<span class="muted">not captured yet</span>`
      : `${lvBadge(snap.status)} <span class="small">${esc(lvDay(snap.captured_at))}</span><div class="small muted">${snap.fields} fields · ${snap.branches_explored ?? 0} answers tried${snap.duration_s != null ? ` · ${lvDur(snap.duration_s)}` : ""}</div>`;
    const syncCell = !s ? `<span class="muted small">${form ? "not synced" : ""}</span>`
      : s.status !== "ok" ? `<span class="small warn-text">not compared: the capture is ${esc(s.status.replace(/_/g, " "))}</span>`
      : `<span class="small">${matched}/${p.questions.length} matched</span><div class="chips">${Object.entries(counts).map(([k, n]) => `<span class="badge ${k === "new" || k === "missing" ? "warning" : ""}">${n} ${LV_KINDS[k]}</span>`).join("") || `<span class="badge success">no differences</span>`}</div>`;
    const infoCell = infos.map((f) => { const sn = fw.snapshots[f.id]; return sn ? `${lvBadge(sn.status)} <span class="small">${esc(lvDay(sn.captured_at).slice(0, 10))}</span>` : `<span class="muted small">not captured</span>`; }).join("<br>") || `<span class="muted small">–</span>`;
    const verCell = versions.length ? `<span class="small">${versions.length} · newest ${esc(lvDay(newest.captured_at).slice(0, 10))}</span>` : `<span class="muted small">–</span>`;
    const revCell = rv ? `<span class="small ${changedSinceReview ? "warn-text" : ""}">${changedSinceReview ? "changed since review" : "reviewed"} ${esc(rv.date)}</span>` : (newest ? `<span class="small muted">never</span>` : "");
    const open = LV.open.has(p.slug);
    const main = `<tr class="${changedSinceReview ? "lv-attn" : ""}"><td><a href="#/platform/${esc(p.slug)}">${esc(p.name)}</a>${form ? `<div class="small muted mono">${esc(form.id)}</div>` : ""}</td>
      <td>${formCell}</td><td>${syncCell}</td><td>${infoCell}</td><td>${verCell}</td><td>${revCell}</td>
      <td>${form ? `<button class="btn btn-small" data-live="toggle" data-slug="${esc(p.slug)}" aria-expanded="${open}">${open ? "Hide" : "Details"}</button>` : ""}</td></tr>`;
    return main + (open ? `<tr class="lv-detail"><td colspan="7">${lvDetail(p, form, s, versions)}</td></tr>` : "");
  });
  const unmapped = fw.platforms.filter((f) => !slugs.has(f.mapper_slug) && !platformBySlug(f.mapper_slug));
  el.innerHTML = `<div class="card"><div class="table-wrap"><table class="ops lv-table"><thead><tr><th>Platform</th><th>Form capture</th>
      <th>Against the mapping</th><th>Info page</th><th>Versions</th><th>Reviewed</th><th></th></tr></thead><tbody>${rows.join("")}</tbody></table></div></div>
    ${fw.sync ? `<p class="small muted">Last sync with the mapper: ${esc(lvDay(fw.sync.generated))}.</p>` : `<p class="small muted">Not synced with the mapper yet.</p>`}
    ${unmapped.length ? `<p class="small muted">Also watched (no platform in the mapping): ${unmapped.map((f) => `${esc(f.name)} <span class="mono">(${esc(f.id)}${f.kind === "page" ? ", info page" : ""})</span>`).join(", ")}.</p>` : ""}`;
}

function lvDetail(p, form, s, versions) {
  const groups = {};
  for (const i of s?.items || []) (groups[i.kind] ||= []).push(i);
  const diffs = Object.entries(groups).filter(([k]) => LV_KINDS[k]).map(([k, items]) => `<h4>${esc(LV_KINDS[k])} (${items.length})</h4><ul class="small">${items.map((i) =>
    `<li>${i.key ? `<a href="#/platform/${esc(p.slug)}?q=${encodeURIComponent(i.key)}">${esc(i.key)}</a> ` : ""}${esc(String(i.text || "").slice(0, 120))}${i.detail ? ` <span class="muted">— ${esc(i.detail.slice(0, 200))}</span>` : ""}</li>`).join("")}</ul>`).join("");
  const d = LV.diffs[form.id] || {};
  const opts = (sel) => versions.map((v, i) => `<option value="${esc(v.files.json)}" ${sel === i ? "selected" : ""}>${esc(lvDay(v.captured_at))} · ${v.fields} fields · ${esc(v.sha.slice(0, 8))}</option>`).join("");
  const timeline = versions.length ? `<ol class="lv-timeline small">${versions.map((v, i) => `<li><span class="mono">${esc(lvDay(v.captured_at))}</span> · ${v.fields} fields · ${v.branches ?? "?"} answers tried
      ${v.files.png ? ` · <a href="/api/live/file?path=${encodeURIComponent(v.files.png)}" target="_blank" rel="noopener">screenshot</a>` : ""}
      ${v.files.mhtml ? ` · <a href="/api/live/file?path=${encodeURIComponent(v.files.mhtml)}" download>page (.mhtml)</a>` : ""}
      ${p.live_reviewed?.sha === v.sha ? ` <span class="badge success">reviewed</span>` : ""}${i === versions.length - 1 ? ` <span class="badge">newest</span>` : ""}</li>`).join("")}</ol>` : `<p class="small muted">No versions archived yet: the next run keeps one.</p>`;
  const compare = versions.length > 1 ? `<div class="toolbar small"><label>From <select data-lv-a="${esc(form.id)}">${opts(d.a ?? versions.length - 2)}</select></label>
      <label>to <select data-lv-b="${esc(form.id)}">${opts(d.b ?? versions.length - 1)}</select></label>
      <button class="btn btn-small" data-live="compare" data-id="${esc(form.id)}" data-slug="${esc(p.slug)}">Compare</button></div>
      ${d.result ? lvDiffList(d.result) : ""}` : "";
  const newest = versions[versions.length - 1];
  return `<div class="lv-detail-grid"><div><h3>Differences to the mapping</h3>${s ? (s.status !== "ok" ? `<p class="warn-text">formwatch status ${esc(s.status)} ${esc(s.detail || "")}</p>` : "") + (diffs || `<p class="small muted">None.</p>`) : `<p class="small muted">Not synced yet: Sync with mapper.</p>`}
      <p class="small muted">Full report: mappings/live/${esc(p.slug)}.md</p></div>
    <div><h3>Versions of the form</h3>${timeline}${compare}
      ${newest ? `<div class="toolbar"><button class="btn btn-small" data-live="review" data-slug="${esc(p.slug)}" data-id="${esc(form.id)}" ${p.live_reviewed?.sha === newest.sha ? "disabled" : ""}>Mark newest version as reviewed</button>
        <span class="small muted">records that the mapping was checked against it (saved with the ground truth)</span></div>` : ""}</div></div>`;
}

function lvDiffList(ch) {
  if (ch.error) return `<p class="err-text">${esc(ch.error)}</p>`;
  if (!ch.length) return `<p class="small muted">The two versions record the same form.</p>`;
  return `<ul class="small lv-difflist">${ch.map((c) => `<li><span class="badge">${esc(c.area)}</span> <strong>${esc(c.item)}</strong>: ${esc(c.change)}${c.old ? ` <del>${esc(c.old.slice(0, 300))}</del>` : ""}${c.new ? ` <ins>${esc(c.new.slice(0, 300))}</ins>` : ""}</li>`).join("")}</ul>`;
}

/* ---------- recent changes (changes.csv) ---------- */
function drawLiveChanges() {
  const el = $("#live-changes");
  if (!el || !LV.fw) return;
  const all = LV.fw.changes.filter((c) => c.change !== "baseline");
  const plats = [...new Set(all.map((c) => c.platform))].sort();
  const rows = all.filter((c) => !LV.changeFilter || c.platform === LV.changeFilter).slice(0, 100);
  el.innerHTML = `<div class="toolbar small"><label>Platform <select data-lv-filter>${["", ...plats].map((p) => `<option ${p === LV.changeFilter ? "selected" : ""} value="${esc(p)}">${esc(p || "all")}</option>`).join("")}</select></label>
      <span class="muted">from formwatch's data/changes.csv, newest first</span></div>
    ${rows.length ? `<div class="card"><div class="table-wrap"><table class="ops"><thead><tr><th>Date</th><th>Platform</th><th>Item</th><th>Change</th><th>Before → now</th></tr></thead><tbody>
      ${rows.map((c) => `<tr><td class="mono small">${esc(c.date)}</td><td>${esc(c.platform)}</td><td class="small">${esc(c.item.slice(0, 90))}</td><td>${esc(c.change)}</td>
        <td class="small">${c.old ? `<del>${esc(c.old.slice(0, 160))}</del> ` : ""}${c.new ? `<ins>${esc(c.new.slice(0, 160))}</ins>` : ""}</td></tr>`).join("")}</tbody></table></div></div>` : `<p class="small muted">No changes recorded.</p>`}`;
}

/* ---------- actions ---------- */
function lvRunDialog() {
  const fw = LV.fw; if (!fw) return;
  const est = (f) => fw.snapshots[f.id]?.duration_s;
  const group = (title, list) => list.length ? `<fieldset><legend>${esc(title)} <button type="button" class="btn btn-small btn-ghost" data-live="toggle-all">all/none</button></legend>
    ${list.map((f) => `<label class="check"><input type="checkbox" name="lv-p" value="${esc(f.id)}" data-est="${est(f) ?? 60}" ${f.kind === "form" ? "checked" : ""}> ${esc(f.name)}
      <span class="small muted">${est(f) != null ? lvDur(est(f)) : ""}</span></label>`).join("")}</fieldset>` : "";
  showDialog(`<h2>Run formwatch</h2>
    <p class="small muted">Opens each form in the signed-in browser profile and records it; nothing is submitted. Only one run at a time.</p>
    <div class="lv-dialog">${group("Signed-in forms", fw.platforms.filter((f) => f.kind === "form" && f.login_required))}
      ${group("Public forms", fw.platforms.filter((f) => f.kind === "form" && !f.login_required))}
      ${group("Info pages", fw.platforms.filter((f) => f.kind === "page"))}</div>
    <label class="check"><input type="checkbox" id="lv-sessions"> Only check that the sign-ins still work (fast; signed-in forms only)</label>
    <p class="small" id="lv-est"></p>
    <div class="toolbar"><button type="button" class="btn btn-primary" data-live="run-start">Start run</button></div>`);
  lvEstimate();
}
function lvEstimate() {
  const boxes = [...document.querySelectorAll("input[name=lv-p]:checked")];
  const secs = boxes.reduce((t, b) => t + Number(b.dataset.est || 60), 0);
  const el = $("#lv-est");
  if (el) el.textContent = `${boxes.length} selected · about ${lvDur(secs)} (from the last captures), plus the linked legal documents`;
}

const LIVE_ACTIONS = {
  "run-dialog": lvRunDialog,
  "toggle-all"(el) {
    const boxes = [...el.closest("fieldset").querySelectorAll("input[name=lv-p]")];
    const on = !boxes.every((b) => b.checked);
    boxes.forEach((b) => { b.checked = on; });
    lvEstimate();
  },
  async "run-start"() {
    const ids = [...document.querySelectorAll("input[name=lv-p]:checked")].map((b) => b.value);
    try {
      await livePost("/api/live/run", { platforms: ids, sessions_only: $("#lv-sessions").checked });
    } catch (e) { $("#lv-est").innerHTML = `<span class="err-text">${esc(e.message)}</span>`; return; }
    $("#dialog").close(); LV.finished = false; setStatus("formwatch run started");
    setTimeout(pollLive, 800);
  },
  async stop() {
    if (!confirm("Stop the formwatch run? Platforms captured so far are kept.")) return;
    try { await livePost("/api/live/stop"); setStatus("Stopping formwatch…"); } catch (e) { setStatus(e.message, "error"); }
    setTimeout(pollLive, 800);
  },
  async sync() {
    setStatus("Comparing the captures with the mapping…");
    let res;
    try { res = await livePost("/api/live/sync"); } catch (e) { setStatus(e.message, "error"); return; }
    S.live = res.live || S.live; updateIssueCount();
    LV.finished = false;
    setStatus(res.ok ? "Synced with the live forms" : "Sync failed", res.ok ? "" : "error");
    showDialog(`<h2>Sync with mapper ${res.ok ? "done" : "failed"}</h2><p class="small muted">Differences are under Issues and in mappings/live/. The ground truth was not changed.</p><pre>${esc(res.output)}</pre>`);
    await loadLive();
  },
  toggle(el) {
    const slug = el.dataset.slug;
    if (LV.open.has(slug)) LV.open.delete(slug); else LV.open.add(slug);
    drawLiveStatus();
  },
  async compare(el) {
    const { id, slug } = el.dataset;
    const a = $(`[data-lv-a="${CSS.escape(id)}"]`); const b = $(`[data-lv-b="${CSS.escape(id)}"]`);
    LV.diffs[id] = { a: a.selectedIndex, b: b.selectedIndex, result: null };
    try {
      LV.diffs[id].result = await liveFetch(`/api/live/diff?platform=${encodeURIComponent(id)}&a=${encodeURIComponent(a.value)}&b=${encodeURIComponent(b.value)}`);
    } catch (e) { LV.diffs[id].result = { error: e.message }; }
    LV.open.add(slug); drawLiveStatus();
  },
  review(el) {
    const p = platformBySlug(el.dataset.slug); const versions = LV.fw.history?.platforms?.[el.dataset.id] || [];
    const v = versions[versions.length - 1];
    if (!p || !v) return;
    p.live_reviewed = { formwatch: el.dataset.id, captured_at: v.captured_at, sha: v.sha, date: new Date().toISOString().slice(0, 10) };
    markDirty(); drawLiveStatus();
  },
};

document.addEventListener("click", (ev) => {
  const el = ev.target.closest("[data-live]");
  if (!el) return;
  const fn = LIVE_ACTIONS[el.dataset.live];
  if (fn) { ev.preventDefault(); fn(el, ev); }
});
document.addEventListener("change", (ev) => {
  if (ev.target.matches("input[name=lv-p]")) lvEstimate();
  if (ev.target.matches("[data-lv-filter]")) { LV.changeFilter = ev.target.value; drawLiveChanges(); }
});

/* ---------- polling: every second on this page while a run is going, else every 15 s (the tab's dot) ---------- */
function scheduleLivePoll() {
  clearTimeout(LV.timer);
  const fast = onLivePage() && LV.prog?.running?.length;
  LV.timer = setTimeout(pollLive, fast ? 1000 : 15000);
}
async function pollLive() {
  if (document.hidden) { scheduleLivePoll(); return; }
  try { LV.prog = await liveFetch("/api/live/progress"); } catch { scheduleLivePoll(); return; }
  const running = LV.prog.running.length > 0;
  const tab = document.querySelector('.tabs a[data-tab="live"]');
  if (tab) tab.classList.toggle("lv-running", running);
  if (onLivePage() && LV.fw) {
    if (LV.wasRunning && !running) {
      LV.finished = true;
      try { LV.fw = await liveFetch("/api/live"); } catch { /* keep the old state */ }
      drawLiveStatus(); drawLiveChanges();
    }
    drawLiveProgress();
  }
  LV.wasRunning = running;
  scheduleLivePoll();
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) pollLive(); });
window.addEventListener("hashchange", () => { if (onLivePage()) scheduleLivePoll(); });
setTimeout(pollLive, 1500);
