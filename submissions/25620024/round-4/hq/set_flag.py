#!/usr/bin/env python3
"""Turn one feature flag on or off (hq/flags.json) and record it in hq/changes.jsonl through log_change.py.
  python3 hq/set_flag.py --dir <round-4> --flag freeze --on|--off --why "..." """
import argparse, json, subprocess, sys
from pathlib import Path
KNOWN = ("mixed_quote_sum", "freeze", "stockout_exception", "bulk_confirm_first", "inventory_target", "range_expand", "c_trial_rice5", "apple_trial")
ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--flag", required=True, choices=KNOWN)
g = ap.add_mutually_exclusive_group(required=True); g.add_argument("--on", action="store_true"); g.add_argument("--off", action="store_true")
ap.add_argument("--why", required=True)
for k in ("--metric", "--baseline", "--success", "--stop", "--verdict-at"): ap.add_argument(k, required=True)   # 13주차 5): how it is judged
a = ap.parse_args()
p = Path(a.dir) / "hq" / "flags.json"
try: f = json.loads(p.read_text(encoding="utf-8"))
except (OSError, ValueError): f = {}
old, f[a.flag] = f.get(a.flag), bool(a.on)
tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8"); tmp.replace(p)
subprocess.run([sys.executable, str(Path(__file__).with_name("log_change.py")), "--dir", a.dir, "--source", "diagnosis", "--kind", "policy",
                "--what", f"flag {a.flag}: {old} -> {f[a.flag]} · {a.why}", "--metric", a.metric, "--baseline", a.baseline, "--success", a.success,
                "--stop", a.stop, "--verdict-at", a.verdict_at], check=True)
print(a.flag, old, "->", f[a.flag])
