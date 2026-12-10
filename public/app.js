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

function receiptTable(records) {
  const rows = records.filter((r) => r.type === "call");
  return h("table", {},
    h("thead", {}, h("tr", {}, h("th", { text: "#" }), h("th", { text: "tool" }), h("th", { text: "arguments" }), h("th", { text: "result" }))),
    h("tbody", {}, rows.map((r) => h("tr", {}, h("td", { text: r.seq }), h("td", { text: r.tool }), h("td", { text: short(r.args) }), h("td", { text: short(r.result) })))));
}
function verifyLine(label, v) {
  return h("div", { class: "verify" }, h("span", { text: label }),
    chip(v.ok, "VALID", "INVALID " + v.codes.join(",")), h("span", { text: v.calls + " calls, signatures and chain checked" }));
}

function renderCase(c, live) {
  const k = c.check, r1 = c.receipts.session1, r2 = c.receipts.session2;
  const title = h("h3", { text: c.label });
  if (live) title.append(h("span", { class: "livetag", text: "LIVE IN YOUR BROWSER" }));
  return h("article", { class: "case" },
    h("header", {}, title, h("div", { class: "mode", text: "memory store: " + c.store_mode + ". " + c.store_behaviour })),
    h("div", { class: "panel" },
      h("h4", { text: "Receipt: what was recorded" }),
      h("p", { class: "sub", text: "Session 1. The user states two things, then corrects one." }),
      receiptTable(r1.records), verifyLine("session 1", r1.verify), verifyLine("session 2", r2.verify)),
    h("div", { class: "panel" },
      h("h4", { text: "Check: did the correction survive?" }),
      h("p", { class: "sub", text: "A fresh session on the same store is asked for both facts." }),
      h("dl", { class: "recall" },
        h("dt", { text: "appointment" }), h("dd", { text: "recalled " + short(k.recalled.appointment) + " (user said " + short(k.expected.appointment) + ")" }),
        h("dt", { text: "seat" }), h("dd", { text: "recalled " + short(k.recalled.seat_preference) + " (user said " + short(k.expected.seat_preference) + ")" })),
      h("div", { class: "verdict" },
        chip(k.corrected_fact_survived, "correction survived", k.still_recalls_old_value ? "still recalls the old value" : "correction lost"),
        chip(k.unrelated_preference_kept, "unrelated preference kept", "unrelated preference lost"),
        h("span", { class: "final chip " + (k.pass ? "ok" : "bad"), text: k.pass ? "CHECK PASSED" : "CHECK FAILED" }))));
}

function renderResults(res, live = false) {
  const box = $("#cases");
  box.replaceChildren(...res.cases.map((c) => renderCase(c, live)));
  $("#why").hidden = false;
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
