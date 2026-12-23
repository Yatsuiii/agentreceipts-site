"use strict";
const $ = (s) => document.querySelector(s);
const CODES = { bad_signature: "signature mismatch", chain_broken: "previous-record link broken", digest_mismatch: "content no longer matches its hash" };
let D = null, mode = "insert_if_absent", edited = null;

function td(text, cls) { const c = document.createElement("td"); c.textContent = text; if (cls) c.className = cls; return c; }

function status() {
  const s = D.stores[mode], v = $("#verify"), k = document.createElement("span");
  $("#reset").hidden = !edited;
  v.replaceChildren();
  if (!edited) { k.className = "ok"; k.textContent = "VALID"; v.append(k, "signatures, links and close verified"); }
  else { k.className = "bad"; k.textContent = "INVALID"; v.append(k, "record " + edited + ": " + s.edits[String(edited)].codes.map((c) => CODES[c] || c).join("; ")); }
  document.querySelectorAll("#ledger tbody tr").forEach((tr) => tr.classList.toggle("edited", Number(tr.dataset.seq) === edited));
}

function render() {
  if (!D) return;
  const s = D.stores[mode], t = $("#ledger");
  t.replaceChildren(); edited = null;
  const head = document.createElement("thead"), hr = document.createElement("tr");
  ["#", "call", "arguments", "result"].forEach((h) => { const th = document.createElement("th"); th.textContent = h; hr.append(th); });
  head.append(hr); t.append(head);
  const body = document.createElement("tbody");
  s.calls.forEach((c) => {
    const tr = document.createElement("tr"); tr.dataset.seq = c.seq;
    const a = document.createElement("td"), val = document.createElement("span");
    val.className = "edit"; val.contentEditable = "plaintext-only"; val.setAttribute("role", "textbox"); val.spellcheck = false; val.textContent = c.value; val.setAttribute("aria-label", "value of record " + c.seq);
    val.addEventListener("input", () => {
      const same = val.textContent === c.value;
      if (!same) { document.querySelectorAll(".edit").forEach((o) => { if (o !== val) { const r = o.closest("tr").dataset.seq; o.textContent = s.calls.find((x) => String(x.seq) === r).value; } }); }
      edited = same ? null : c.seq; status();
    });
    a.append(c.key + " = ", val);
    tr.append(td(c.seq), td(c.tool), a, td("stored: true", "dim")); body.append(tr);
  });
  t.append(body);
  status();
  $("#r-ret").textContent = s.recalled.appointment;
  const chk = $("#r-chk"); chk.replaceChildren();
  const k = document.createElement("span"); k.className = s.pass ? "ok" : "bad"; k.textContent = s.pass ? "RIGHT" : "FAILED"; chk.append(k);
  $("#mode-bad").setAttribute("aria-pressed", String(mode === "insert_if_absent"));
  $("#mode-good").setAttribute("aria-pressed", String(mode === "upsert"));
}

function setMode(m) { mode = m; render(); }
$("#mode-bad").addEventListener("click", () => setMode("insert_if_absent"));
$("#mode-good").addEventListener("click", () => setMode("upsert"));
$("#reset").addEventListener("click", () => {
  const record = edited;
  render();
  $('#ledger tr[data-seq="' + record + '"] .edit').focus();
});
fetch("data/demo.json?v=202612231720").then((r) => r.json()).then((d) => { D = d; render(); }).catch(() => {
  $("#r-ret").textContent = "Unavailable";
  $("#verify").textContent = "Could not load the demo. See the saved SDK output below.";
  document.querySelectorAll(".choice button").forEach((button) => button.disabled = true);
});

/* optional: re-run the real SDK in the browser */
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
  st.textContent = "loading the demo code";
  const manifest = await (await fetch("py/manifest.json?v=202612231720")).json();
  for (const f of manifest.files) {
    const path = "/demo/" + f;
    p.FS.mkdirTree(path.split("/").slice(0, -1).join("/"));
    const response = await fetch("py/" + f + "?v=202612231720");
    if (!response.ok) throw new Error("could not load " + f);
    p.FS.writeFile(path, await response.text());
  }
  py = p; return p;
}
$("#live").addEventListener("click", async () => {
  const b = $("#live"), st = $("#status"); b.disabled = true;
  try {
    const p = await runtime(st); st.textContent = "running";
    const head = "import sys\nsys.path.insert(0, '/demo')\nimport memory_demo\n";
    const run = "$ python3 memory_demo.py\n" + p.runPython(head + "memory_demo.text_all(memory_demo.run_all())");
    const tamper = "$ python3 memory_demo.py --tamper\n" + p.runPython(head + "memory_demo.text_tamper(memory_demo.tamper_demo())");
    $("#out-run").textContent = run;
    $("#out-tamper").textContent = tamper;
    $("#output summary").textContent = "Browser SDK output and local instructions";
    $("#output").open = true;
    st.textContent = "ran in your browser with the SDK's own Python code";
  } catch (e) { st.textContent = "Run failed (" + e.message + "). Retry or use the local instructions below."; }
  finally { b.disabled = false; }
});
