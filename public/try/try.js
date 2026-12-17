"use strict";
const $ = (s, el) => (el || document).querySelector(s);
const el = (tag, attrs, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  kids.flat().forEach((c) => c != null && e.append(c));
  return e;
};

const V = "202612171400";
const STORES = {
  none: "Working store: a write replaces the old value, forget removes it.",
  dropped_correction: "A write to an existing topic is ignored and still reports success.",
  stale_rank: "The correction is saved, but recall returns the oldest value first and only.",
  append_only: "Writes are added, never replaced, so recall returns old and new together.",
  whole_document: "Each session writes back its whole copy of the user's memory, so an older session undoes newer writes.",
  forget_ignored: "Forget reports success and removes nothing.",
  truncated: "Values are cut to 24 characters and the write still reports success.",
  merged_users: "Memory is not separated per user.",
};
const CONDITIONS = {
  retry: "The client sends the correction twice, as after a timeout.",
  two_sessions: "A session opened before the correction writes an unrelated note after it.",
  second_user: "Another user states the original, uncorrected fact.",
};
const CODES = { bad_signature: "signature does not verify", chain_broken: "link to the previous record is broken",
  digest_mismatch: "content no longer matches its hash", untrusted_key: "not signed by the trusted key",
  unclosed: "no closing record (truncated?)", count_mismatch: "call count does not match the close record",
  sequence: "records out of order", malformed: "a line is not a valid record", clock_backwards: "time goes backwards",
  session_mismatch: "a record from another session" };

let cases = [];

/* ---------------------------------------------------------------- case editor */
function blank() { return { id: "case-" + (cases.length + 1), said: "", correction: "", ask: "", expect: "", not: "" }; }

function field(label, c, key, cls, obj) {
  const o = obj || c;
  const i = el("input", { value: o[key] || "", spellcheck: "false", "aria-label": label });
  i.addEventListener("input", () => { o[key] = i.value; syncJson(); });
  return el("label", { class: "f " + (cls || "") }, label, i);
}

function renderCases() {
  const list = $("#case-list");
  list.replaceChildren();
  cases.forEach((c, n) => {
    const keep = (c.keep && c.keep[0]) || null;
    const idIn = el("input", { value: c.id, spellcheck: "false", "aria-label": "Case id" });
    idIn.addEventListener("input", () => { c.id = idIn.value.trim(); syncJson(); });
    const fg = el("input", { type: "checkbox", "aria-label": "Forget instead of correct" });
    fg.checked = !!c.forget;
    const corr = field("Correction", c, "correction", "span3");
    const exp = field("Answer must contain", c, "expect", "");
    fg.addEventListener("change", () => {
      if (fg.checked) { c.forget = true; delete c.correction; delete c.expect; } else { delete c.forget; c.correction = ""; c.expect = ""; }
      renderCases(); syncJson();
    });
    const kp = keep || {};
    const keepBox = el("div", { class: "sub" }, "Unrelated fact that must survive (optional)");
    const kf = (label, k) => {
      const i = el("input", { value: kp[k] || "", spellcheck: "false", "aria-label": label });
      i.addEventListener("input", () => {
        if (!c.keep || !c.keep.length) c.keep = [{ id: c.id + "-keep" }];
        c.keep[0][k] = i.value;
        if (!c.keep[0].said && !c.keep[0].ask && !c.keep[0].expect) { c.keep.shift(); if (!c.keep.length) delete c.keep; }
        syncJson();
      });
      return el("label", { class: "f" }, label, i);
    };
    const more = c.keep && c.keep.length > 1 ? el("p", { class: "fine sub", text: `${c.keep.length - 1} more kept fact(s) in the JSON.` }) : null;
    const card = el("div", { class: "case" },
      el("div", { class: "case-head" }, idIn,
        el("label", { class: "chk" }, fg, "Forget instead of correct"),
        el("button", { type: "button", class: "rm", text: "Remove", onclick: () => { cases.splice(n, 1); renderCases(); syncJson(); } })),
      el("div", { class: "grid" },
        field("User says", c, "said", "span3"),
        c.forget ? null : corr,
        field("Fresh session asks", c, "ask", c.forget ? "span2" : ""),
        c.forget ? null : exp,
        field("Must not contain", c, "not", ""),
        keepBox, kf("User says", "said"), kf("Asks", "ask"), kf("Must contain", "expect"), more));
    list.append(card);
  });
}

function clean() {
  return cases.map((c) => {
    const o = {};
    for (const [k, v] of Object.entries(c)) if (v !== "" && v != null && !(Array.isArray(v) && !v.length)) o[k] = v;
    if (o.keep) o.keep = o.keep.map((k) => Object.fromEntries(Object.entries(k).filter(([, v]) => v !== "")));
    return o;
  });
}
function syncJson() { $("#cases-json").value = JSON.stringify({ cases: clean() }, null, 1); }

$("#add-case").addEventListener("click", () => { cases.push(blank()); renderCases(); syncJson(); });
$("#load-example").addEventListener("click", loadExamples);
$("#apply-json").addEventListener("click", () => {
  const m = $("#json-msg");
  try {
    const d = JSON.parse($("#cases-json").value);
    const list = Array.isArray(d) ? d : d.cases;
    if (!Array.isArray(list)) throw new Error('expected {"cases": [...]}');
    cases = list; renderCases(); m.textContent = list.length + " case(s) loaded";
  } catch (e) { m.textContent = "Not loaded: " + e.message; }
});
$("#save-json").addEventListener("click", () => download(new Blob([$("#cases-json").value], { type: "application/json" }), "cases.json"));

async function loadExamples() {
  try {
    const d = await (await fetch("../py/examples.json?v=" + V)).json();
    cases = d.cases; renderCases(); syncJson();
  } catch (e) { cases = [blank()]; renderCases(); syncJson(); }
}

/* ---------------------------------------------------------------- options */
function renderOpts() {
  const mk = (box, items, name) => Object.entries(items).forEach(([k, d]) => {
    const i = el("input", { type: "checkbox", name, value: k }); i.checked = true;
    box.append(el("label", {}, i, el("span", { class: "nm", text: k }), el("span", { class: "ds", text: d })));
  });
  mk($("#store-list"), STORES, "store");
  mk($("#cond-list"), CONDITIONS, "cond");
}
const picked = (name) => [...document.querySelectorAll(`input[name=${name}]:checked`)].map((i) => i.value);

/* ---------------------------------------------------------------- python runtime */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
let py = null;
function loadScript(src, integrity) {
  return new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.crossOrigin = "anonymous"; if (integrity) s.integrity = integrity; s.onload = ok; s.onerror = () => no(new Error("could not load " + src)); document.head.append(s); });
}
async function runtime(st) {
  if (py) return py;
  st.textContent = "loading the Python runtime";
  if (!window.loadPyodide) await loadScript(PYODIDE + "pyodide.js", window.PYODIDE_SRI);
  const p = await window.loadPyodide({ indexURL: PYODIDE });
  st.textContent = "loading the code";
  const manifest = await (await fetch("../py/manifest.json?v=" + V)).json();
  for (const f of manifest.files) {
    const path = "/demo/" + f;
    p.FS.mkdirTree(path.split("/").slice(0, -1).join("/"));
    const r = await fetch("../py/" + f + "?v=" + V);
    if (!r.ok) throw new Error("could not load " + f);
    p.FS.writeFile(path, await r.text());
  }
  p.runPython("import sys, json\nsys.path.insert(0, '/demo')\nimport correction_check as cc\n_rep = None");
  py = p; return p;
}

/* ---------------------------------------------------------------- run + results */
let R = null;
$("#live").addEventListener("click", async () => {
  const b = $("#live"), st = $("#status");
  const stores = picked("store"), conds = picked("cond");
  if (!stores.length) { st.textContent = "Pick at least one store."; return; }
  b.disabled = true;
  try {
    const p = await runtime(st);
    st.textContent = "running";
    p.globals.set("CASES", JSON.stringify({ cases: clean() }));
    p.globals.set("STORES_PICKED", JSON.stringify(stores));
    p.globals.set("CONDS", JSON.stringify(conds));
    const out = p.runPython(`
_cases = cc.load_cases(json.loads(CASES))
if _rep is not None and _rep.get("_tmp"): _rep["_tmp"].cleanup()
_rep = cc.run(_cases, {s: cc.SimStore(s) for s in json.loads(STORES_PICKED)}, conditions=json.loads(CONDS))
json.dumps(cc.public(_rep))`);
    R = JSON.parse(out);
    renderResults();
    const n = Object.values(R.summary).reduce((a, s) => a + s.passed + s.failed + s.skipped, 0);
    st.textContent = `ran ${n} case runs in your browser`;
  } catch (e) {
    st.textContent = "Run failed: " + String(e.message || e).split("\n").filter(Boolean).pop();
  } finally { b.disabled = false; }
});

function mark(pass) {
  if (pass === null) return el("span", { class: "dim", text: "SKIP" });
  return el("span", { class: pass ? "ok" : "bad", text: pass ? "PASS" : "FAIL" });
}

function renderResults() {
  $("#results").hidden = false; $("#detail").hidden = true;
  $("#pubkey").textContent = R.actor + "=" + R.public_key;
  const stores = Object.keys(R.results), t = $("#matrix");
  t.replaceChildren();
  t.append(el("thead", {}, el("tr", {}, el("th", { text: "case" }), stores.map((s) => el("th", { class: "st", text: s, title: STORES[s] })))));
  const ids = R.results[stores[0]].map((r) => r.id);
  const body = el("tbody");
  ids.forEach((id, i) => body.append(el("tr", {}, el("td", { text: id }), stores.map((s) => {
    const r = R.results[s][i];
    const td = el("td", { class: "cell", tabindex: "0", title: r.problems.join("; ") || (r.skipped || "pass") }, mark(r.pass));
    const open = () => { document.querySelectorAll("#matrix td.sel").forEach((x) => x.classList.remove("sel")); td.classList.add("sel"); detail(s, r); };
    td.addEventListener("click", open); td.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    return td;
  }))));
  t.append(body);
  t.append(el("tfoot", {}, el("tr", {}, el("td", { text: "passed" }), stores.map((s) => el("td", { text: `${R.summary[s].passed}/${R.results[s].length}` }))),
    el("tr", {}, el("td", { text: "receipts" }), stores.map((s) => el("td", {}, el("span", { class: R.summary[s].receipts_valid ? "ok" : "bad", text: R.summary[s].receipts_valid ? "VALID" : "INVALID" }))))));
}

function detail(store, r) {
  const d = $("#detail"); d.hidden = false; d.replaceChildren();
  d.append(el("h3", {}, `${r.id} on ${store}: `, mark(r.pass)), el("p", { class: "fine", text: STORES[store] || "" }));
  if (r.skipped) { d.append(el("p", { text: r.skipped })); return; }
  if (r.problems.length) d.append(el("ul", {}, r.problems.map((p) => el("li", { text: p }))));
  d.append(el("p", { class: "fine", text: "Fresh session recalled:" }), el("ul", {}, (r.recalled.length ? r.recalled : ["(nothing)"]).map((m) => el("li", { text: JSON.stringify(m) }))));
  for (const [k, v] of Object.entries(r.kept || {})) d.append(el("p", { class: "fine", text: `Kept fact ${k}:` }), el("ul", {}, (v.length ? v : ["(nothing)"]).map((m) => el("li", { text: JSON.stringify(m) }))));
  d.append(el("p", { class: "fine", text: "Receipts for this case (open one in the verifier):" }),
    el("div", { class: "rc" }, r.receipts.map((name) => el("button", { type: "button", class: "btn", text: name, onclick: () => toVerifier(store, name) }))));
}

function toVerifier(store, name) {
  py.globals.set("RB", store); py.globals.set("RN", name);
  $("#rcpt").value = py.runPython("cc.receipt_text(_rep, RB, RN)");
  $("#rkey").value = R.public_key;
  $("#vout").replaceChildren();
  $("#verify").scrollIntoView({ behavior: "smooth" });
}

$("#download").addEventListener("click", () => {
  const b = py.runPython("cc.bundle(_rep)");
  const bytes = b.toJs ? b.toJs() : b; if (b.destroy) b.destroy();
  download(new Blob([bytes], { type: "application/gzip" }), `correction-check-${R.run}.tar.gz`);
});

function download(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ---------------------------------------------------------------- verifier */
$("#rcpt-file").addEventListener("change", async (e) => { const f = e.target.files[0]; if (f) $("#rcpt").value = await f.text(); });
$("#do-verify").addEventListener("click", async () => {
  const out = $("#vout"), st = $("#status");
  out.textContent = "verifying";
  try {
    const p = await runtime({ set textContent(v) { out.textContent = v; } });
    p.globals.set("RT", $("#rcpt").value); p.globals.set("RK", $("#rkey").value.trim() || null);
    const v = JSON.parse(p.runPython("json.dumps(cc.verify_text(RT, RK))"));
    out.replaceChildren(el("span", { class: v.ok ? "ok" : "bad", text: v.ok ? "VALID" : "INVALID" }),
      `${v.calls} call(s)` + (v.actor ? `, actor ${v.actor}` : ""));
    const f = (v.findings || []).filter((x) => x.code !== "ok");
    if (f.length) out.append(el("ul", {}, f.map((x) => el("li", { text: `${x.line ? "line " + x.line + ": " : ""}${CODES[x.code] || x.code}${CODES[x.code] === x.detail ? "" : " (" + x.detail + ")"}` }))));
    if (!$("#rkey").value.trim()) out.append(el("p", { class: "fine", text: "No key given: signatures are checked, but nothing ties them to anyone." }));
  } catch (e) { out.textContent = "Could not verify: " + String(e.message || e).split("\n").filter(Boolean).pop(); }
  void st;
});

renderOpts();
loadExamples();
