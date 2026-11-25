#!/usr/bin/env python3
"""The close: find when Round 4 ends, and turn stock into cash before it, in code (user 11-25 20:15).

    .venv/bin/python ops/endgame.py            detect the close and print the phase it would set (no writes)
    .venv/bin/python ops/endgame.py --set "2026-12-08 19:00"   set the close by hand (a person read it somewhere)

The grade is the shop wallet's cash at the close; stock left then is worth nothing. The close is not announced yet
(11-25); the market's rules page carries each round's end in one line ("Round 3 Real economy ends Nov 17, 23:59 KST"),
so DETECT reads https://market.ourolabs.ai/rules every hour (watch.py check_endgame) and also the forum's posts from the
market itself. A found close goes to params.endgame.close_ts and endgame.json.

PHASES (hours before the close; each is applied once and logged in logs/params.jsonl as role "endgame"; the guard's
freeze stops the roles from undoing them):
  T-24  no buying: endgame.no_buy, stock.fast_budget 0, shelf target off, plan.max_lines 0
  T-12  sell down: every unit's deadline is the close (agent rule), clear.hours 12, clear.cost_ratio 1.00; fresh and
        long-life multipliers -0.05
  T-6   clear.cost_ratio 0.85, multipliers -0.05 more
  T-3   clear.cost_ratio 0.50 (anything above 0 beats 0)
  T-1   clear.cost_ratio 0.20
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

KST = timezone(timedelta(hours=9))
PARAMS = OPS / "params.json"
PHASES = [  # (hours before close, name, changes {path: value or ("add", delta)})
    (24, "no_buy", {"endgame.no_buy": True, "stock.fast_budget": 0, "shelf.min_units": 0, "shelf.max_units": 0, "plan.max_lines": 0}),
    (12, "sell_down", {"clear.hours": 12, "clear.cost_ratio": 1.0, "price.fresh.A": ("add", -0.05), "price.fresh.B": ("add", -0.05),
                       "price.long_life.d14": ("add", -0.05), "price.long_life.d5": ("add", -0.05)}),
    (6, "clear_85", {"clear.cost_ratio": 0.85, "price.fresh.A": ("add", -0.05), "price.fresh.B": ("add", -0.05),
                     "price.long_life.d14": ("add", -0.05), "price.long_life.d5": ("add", -0.05)}),
    (3, "clear_50", {"clear.cost_ratio": 0.5}),
    (1, "clear_20", {"clear.cost_ratio": 0.2}),
]
MONTHS = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def detect(cfg):
    """(close_ts, source) or (None, None)."""
    _, html, _ = S.fetch(f"{cfg['market']}/rules", timeout=20)
    text = html if isinstance(html, str) else ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
    i = text.find("Round 4")
    while i >= 0:
        seg = text[i:i + 220]
        m = re.search(r"ends ([A-Z][a-z]{2}) (\d{1,2}),? (\d{1,2}):(\d{2}) KST", seg)
        if m and m.group(1) in MONTHS:
            dt = datetime(2026, MONTHS[m.group(1)], int(m.group(2)), int(m.group(3)), int(m.group(4)), tzinfo=KST)
            return dt.timestamp(), f"rules: {m.group(0)}"
        i = text.find("Round 4", i + 7)
    _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=100", timeout=20)
    for p in posts if isinstance(posts, list) else []:
        if p.get("role") in ("market", "admin", "system", "house") or str(p.get("author", "")).lower() in ("market", "admin"):
            m = re.search(r"(?:Round 4|라운드 ?4).{0,80}?(\d{1,2})[/월.]\s?(\d{1,2})일?\s+(\d{1,2}):(\d{2})", p.get("text") or "")
            if m:
                dt = datetime(2026, int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), tzinfo=KST)
                return dt.timestamp(), f"forum #{p.get('id')}"
    return None, None


def _set(params, path, value):
    node, keys = params, path.split(".")
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    old = node.get(keys[-1])
    if isinstance(value, tuple) and value[0] == "add":
        if not isinstance(old, (int, float)):
            return None
        value = round(old + value[1], 3)
    node[keys[-1]] = value
    return old, value


def step(cfg, dry=False, now=None):
    """Detect (hourly) and apply the phases that are due. Returns what it did."""
    now = now or time.time()
    st = S.read_json(cfg["state_dir"] / "endgame.json", {}) or {}
    if now - st.get("checked", 0) >= 3600 or not st.get("close_ts"):
        ts, src = detect(cfg)
        st["checked"] = int(now)
        if ts and ts != st.get("close_ts"):
            st.update(close_ts=int(ts), source=src, found_at=int(now))
    out = {"close_ts": st.get("close_ts"), "source": st.get("source"), "applied": []}
    close = st.get("close_ts")
    if not close:
        if not dry:
            S.write_json_atomic(cfg["state_dir"] / "endgame.json", st)
        return out
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    changes = []
    if (params.get("endgame") or {}).get("close_ts") != close:
        params.setdefault("endgame", {})["close_ts"] = close
        changes.append({"path": "endgame.close_ts", "old": None, "new": close, "why": f"마감 감지: {st.get('source')}"})
    done = set(st.get("phases") or [])
    for hours, name, ch in PHASES:
        if name in done or now < close - hours * 3600:
            continue
        for path, value in ch.items():
            r = _set(params, path, value)
            if r:
                changes.append({"path": path, "old": r[0], "new": r[1], "why": f"마감 {hours}시간 전 단계 {name}"})
        done.add(name)
        out["applied"].append(name)
    st["phases"] = sorted(done)
    if changes and not dry:
        params["version"] = int(params.get("version") or 0) + 1
        params["updated_by"] = "endgame"
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(params, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            for c in changes:
                f.write(json.dumps(dict(c, role="endgame", ts=int(now)), ensure_ascii=False, default=str) + "\n")
        if out["applied"]:                                  # the roles must not undo the phases
            import guard
            g = guard.state(cfg)
            g["freeze_until"] = max(g.get("freeze_until", 0), close)
            guard.save(cfg, g)
    if not dry:
        S.write_json_atomic(cfg["state_dir"] / "endgame.json", st)
    out["changes"] = changes
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", help='close time in KST, "YYYY-MM-DD HH:MM"')
    a = ap.parse_args()
    cfg = S.config()
    if a.set:
        ts = datetime.strptime(a.set, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()
        st = S.read_json(cfg["state_dir"] / "endgame.json", {}) or {}
        st.update(close_ts=int(ts), source="set by hand", found_at=int(time.time()))
        S.write_json_atomic(cfg["state_dir"] / "endgame.json", st)
        print(json.dumps(step(cfg), ensure_ascii=False, indent=1, default=str))
    else:
        print(json.dumps(step(cfg, dry=True), ensure_ascii=False, indent=1, default=str))
