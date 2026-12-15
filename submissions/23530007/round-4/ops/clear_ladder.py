#!/usr/bin/env python3
"""C clearance ladder (owner 12-03 17:05 "14일꺼까지 다 팔리면 13일꺼까지 해봐").

The round closes 12-15 24:00 KST and the grade is the board rank then. C units do not sell at the normal C price and
wait for expiry; the ones that would still be on the shelf near the close are sold off at cost x clear.ladder.ratio
(clear.c_any_ratio_sku, read by the price tool's _cprice). params clear.ladder:
  {"steps": ["2026-12-14", "2026-12-13"], "done": ["2026-12-14"], "ratio": 0.1}
A step "D" = every C unit still on hand at D 00:00 KST (its expiry is later). A step is "done" when its SKUs are in
c_any_ratio_sku; the next step starts only when no C unit of the last done step is left (all sold or gone).

    .venv/bin/python ops/clear_ladder.py      check now (and advance)
"""
import calendar
import json
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
KST = 9 * 3600


def day_start(d):
    return calendar.timegm(time.strptime(d, "%Y-%m-%d")) - KST          # D 00:00 KST as epoch


def step(cfg, now=None):
    now = now or time.time()
    P = json.loads(PARAMS.read_text(encoding="utf-8"))
    cl = P.get("clear") or {}
    ld = cl.get("ladder") or {}
    steps, done = list(ld.get("steps") or []), list(ld.get("done") or [])
    todo = [d for d in steps if d not in done]
    if not todo:
        return None
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    c = [u for u in inv if u.get("kind") == "food" and str(u.get("grade") or "")[:1] == "C"]
    if done:
        left = [u for u in c if float(u.get("expires_at") or 0) >= day_start(done[-1])]
        if left:
            return f"waiting: {len(left)} C units of step {done[-1]} left"
    d = todo[0]
    skus = sorted({u["sku"] for u in c if float(u.get("expires_at") or 0) >= day_start(d)})
    r = float(ld.get("ratio", 0.1))
    m = cl.setdefault("c_any_ratio_sku", {})
    added = [s for s in skus if s not in m]
    for s in skus:
        m[s] = r
    ld["done"] = done + [d]
    cl["ladder"] = ld
    P["clear"] = cl
    P["version"] = int(P.get("version") or 0) + 1
    tmp = PARAMS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(P, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(PARAMS)
    with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"path": "clear.c_any_ratio_sku", "old": None, "new": added,
                            "why": f"clear ladder step {d}: previous step sold out (owner 12-03 '14일꺼까지 다 팔리면 13일꺼까지')",
                            "role": "clear_ladder", "ts": int(now)}, ensure_ascii=False) + "\n")
    return f"step {d}: {len(skus)} SKUs at {r} ({len(added)} new)"


if __name__ == "__main__":
    print(step(S.config()))
