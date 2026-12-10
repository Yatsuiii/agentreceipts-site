"use strict";
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
const $ = (s, el = document) => el.querySelector(s);

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v; else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const chip = (ok, yes, no) => h("span", { class: "chip " + (ok ? "ok" : "bad"), text: ok ? yes : no });
const short = (v) => JSON.stringify(v);
const clip = (x, n = 12) => (x || "").slice(0, n) + "…";
let DATA = null, LIVE = false, PICK = -1;

function receiptTable(records) {
  const rows = records.filter((r) => r.type === "call");
  return h("table", {},
    h("thead", {}, h("tr", {}, h("th", { text: "#" }), h("th", { text: "tool" }), h("th", { text: "arguments" }), h("th", { text: "result" }))),
    h("tbody", {}, rows.map((r) => h("tr", {}, h("td", { text: r.seq }), h("td", { text: r.tool }), h("td", { text: short(r.args) }), h("td", { text: short(r.result) })))));
}
function vline(label, v, closeHash) {
  return h("div", { class: "vline" }, h("span", { class: "lbl", text: label }),
    h("span", { class: "vchip" + (v.ok ? "" : " bad"), text: v.ok ? "VALID" : "INVALID " + v.codes.join(",") }),
    h("span", { class: "lbl", text: v.calls + " calls, signatures and chain checked" }),
    closeHash ? h("div", { class: "tail", text: "chain closed at " + clip(closeHash, 16) }) : null);
}
function fact(name, expected, recalled) {
  const ok = expected === recalled;
  return h("div", { class: "fact " + (ok ? "ok" : "bad") }, h("div", { class: "name", text: name }),
    h("span", { class: "lab", text: "user said" }), h("span", { class: "val", text: expected }),
    h("span", { class: "lab", text: "recalled" }), h("span", { class: "val rec", text: recalled + (ok ? "  ✓" : "  ✕") }));
}

function renderCase(c, live) {
  const k = c.check, r1 = c.receipts.session1, r2 = c.receipts.session2;
  const note = h("p", { class: "case-note" }, h("b", { text: "memory store: " + c.store_mode + ". " }), c.store_behaviour);
  if (live) note.append(h("span", { class: "livetag", text: "LIVE IN YOUR BROWSER" }));
  const receipt = h("div", { class: "rcpt" },
    h("h4", { text: "RECEIPT: WHAT WAS RECORDED" }),
    h("p", { class: "sub", text: "Session 1. The user states two things, then corrects one." }),
    receiptTable(r1.records), vline("session 1", r1.verify, r1.close_hash), vline("session 2", r2.verify, r2.close_hash));
  const verdict = h("div", { class: "verdict-card " + (k.pass ? "pass" : "fail") },
    h("span", { class: "final " + (k.pass ? "ok" : "bad"), text: k.pass ? "CHECK PASSED" : "CHECK FAILED" }),
    h("h4", { text: "CHECK: DID THE CORRECTION SURVIVE?" }),
    h("p", { class: "sub", text: "A fresh session on the same store is asked for both facts." }),
    h("div", { class: "recall" }, fact("appointment", k.expected.appointment, k.recalled.appointment), fact("seat preference", k.expected.seat_preference, k.recalled.seat_preference)),
    h("div", { class: "verdict" },
      chip(k.corrected_fact_survived, "correction survived", k.still_recalls_old_value ? "still recalls the old value" : "correction lost"),
      chip(k.unrelated_preference_kept, "unrelated preference kept", "unrelated preference lost")));
  return [note, receipt, verdict];
}

function renderSwitch(res) {
  const sw = $("#switch");
  sw.replaceChildren(...res.cases.map((c, i) => {
    const b = h("button", { type: "button", role: "tab", "aria-selected": String(i === PICK) },
      h("span", { class: "led " + (c.check.pass ? "ok" : "bad") }), c.label);
    b.addEventListener("click", () => { PICK = i; draw(); });
    return b;
  }));
}
function draw() {
  renderSwitch(DATA);
  $("#cases").replaceChildren(...renderCase(DATA.cases[PICK], LIVE));
  $("#why").hidden = false;
}
function renderResults(res, live = false) {
  DATA = res; LIVE = live;
  if (PICK < 0 || PICK >= res.cases.length) PICK = Math.max(0, res.cases.findIndex((c) => !c.check.pass));
  draw();
}

async function loadStatic() {
  try {
    const res = await (await fetch("data/demo-results.json", { cache: "no-cache" })).json();
    renderResults(res);
  } catch (e) {
    $("#cases").replaceChildren(h("p", { class: "note", text: "Couldn't load the recorded results. Run the demo yourself with the commands below." }));
  }
}

function loadScript(src, integrity) {
  return new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = src; s.crossOrigin = "anonymous"; if (integrity) s.integrity = integrity;
    s.onload = ok; s.onerror = () => no(new Error("Could not load " + src));
    document.head.append(s);
  });
}

async function runLive() {
  const btn = $("#runlive"), st = $("#livestatus");
  btn.disabled = true;
  try {
    st.textContent = "Loading the Python runtime…";
    if (!window.loadPyodide) await loadScript(PYODIDE + "pyodide.js", window.PYODIDE_SRI);
    const py = await window.loadPyodide({ indexURL: PYODIDE });
    st.textContent = "Loading the demo code…";
    const manifest = await (await fetch("py/manifest.json")).json();
    for (const f of manifest.files) {
      const txt = await (await fetch("py/" + f)).text();
      const path = "/demo/" + f;
      py.FS.mkdirTree(path.split("/").slice(0, -1).join("/"));
      py.FS.writeFile(path, txt);
    }
    st.textContent = "Running…";
    const out = py.runPython("import sys, json\nsys.path.insert(0, '/demo')\nimport memory_demo\njson.dumps(memory_demo.run_all())");
    renderResults(JSON.parse(out), true);
    st.textContent = "Done. This ran in your browser with the SDK's own Python code.";
    $("#cases").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    st.textContent = "That didn't work here (" + e.message + "). The recorded results above are from a real run, and the commands below work on any machine with Python.";
  } finally {
    btn.disabled = false;
  }
}

$("#runlive").addEventListener("click", runLive);
loadStatic();
