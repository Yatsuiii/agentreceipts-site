# agentreceipts-site

Source for https://agentreceipts.tech. A static site: a landing page plus a runnable demo of the
[agent-receipts](https://github.com/Yatsuiii/reproduction-receipts/tree/main/agent-receipts) SDK.

The demo (`public/py/memory_demo.py`) is a persistent-memory correction scenario on synthetic data. A user says a dentist
appointment is Tuesday and later corrects it to Thursday. A fresh session is then opened on the same memory store.
Two runs differ in one thing, how the store handles a write to an existing key:

| run | store | receipt | fresh-session check |
|---|---|---|---|
| correction survives | `upsert` | valid | passes: Thursday recalled, unrelated preference kept |
| correction lost | `insert_if_absent` (ignores the write, reports success) | valid | fails: Tuesday recalled |

A valid receipt shows what was recorded. Only the separate check shows whether the correction survived.
This is a demo with synthetic data, not a customer deployment.

## Layout

```
public/              the deployed site (set this as the build output directory; there is no build command)
  index.html, style.css, app.js
  data/demo-results.json   a real run of the demo, rendered on page load
  py/                      the demo and the vendored SDK; the same files run in the browser through Pyodide
  _headers, robots.txt, sitemap.xml
tests/test_demo.py   python3 -m unittest discover -s tests -v
tools/build.py       regenerates data/demo-results.json and py/manifest.json
tools/vendor_sdk.sh  refreshes public/py/agent_receipts from a pinned commit of the SDK
```

## Run it

```sh
cd public/py && python3 memory_demo.py            # both runs, human-readable
python3 memory_demo.py --json                     # full receipts and check results
python3 -m unittest discover -s tests -v          # from the repo root
python3 -m http.server --directory public 8000    # the site, locally
```

Python 3.10+, standard library only. After changing the demo or the SDK, run `python3 tools/build.py`.

## Deploy (Cloudflare Pages)

Connect this repo, framework preset "None", build command empty, build output directory `public`. Add `agentreceipts.tech`
as a custom domain. The page loads the Pyodide runtime from jsDelivr, pinned to 0.26.4 with a subresource-integrity hash.

## SDK pin

`public/py/agent_receipts` is copied from `Yatsuiii/reproduction-receipts` at commit
`c182166adf16605f971bcc7c6a9def17eaee74f1` (MIT). The `adapters/` folder is left out because the demo does not use it.
