#!/usr/bin/env python3
"""kit_preflight.py: before a kit restart, will every tool load and is only shopagent the customer handler? (KIT_UPGRADE_v52.md §3)
The kit loads a tool only when tools/<name>/forge.json's sha256 matches its three files; a tool that does not load is gone."""
import hashlib, json, re, sys
from pathlib import Path
T = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "tools"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
ok, bad, a2a = 0, [], []
for d in sorted(T.iterdir()):
    if not d.is_dir() or d.name.startswith("."): continue
    files = {f: d / f for f in ("permission.yml", "logic.py", "test.py")}
    try: rec = json.loads((d / "forge.json").read_text())
    except Exception: rec = None
    wrong = [f for f, p in files.items() if not p.exists() or not rec or rec.get("sha256", {}).get(f) != sha(p)]
    if wrong: bad.append((d.name, wrong))
    else: ok += 1
    if (d / "permission.yml").exists() and re.search(r"(?m)^\s*handles:.*a2a", (d / "permission.yml").read_text()): a2a.append(d.name)
print(f"tools that load: {ok}, would not load: {len(bad)} {bad}, a2a handlers: {a2a}")
sys.exit(0 if not bad and a2a == ["shopagent"] else 1)
