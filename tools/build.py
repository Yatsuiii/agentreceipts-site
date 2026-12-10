"""Regenerate the files the site loads: data/demo-results.json (a real run of the demo) and py/manifest.json (files for the
in-browser run). Run from the repo root:  python3 tools/build.py"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / "public" / "py"
out = subprocess.run([sys.executable, "memory_demo.py", "--json"], cwd=PY, check=True, capture_output=True, text=True).stdout
(ROOT / "public" / "data" / "demo-results.json").write_text(out)
files = sorted(p.relative_to(PY).as_posix() for p in PY.rglob("*") if p.is_file() and "__pycache__" not in p.parts
               and p.name != "manifest.json" and p.suffix in (".py", ".md"))
(PY / "manifest.json").write_text(json.dumps({"files": files}, indent=1))
print("wrote demo-results.json and manifest.json:", len(files), "files")
