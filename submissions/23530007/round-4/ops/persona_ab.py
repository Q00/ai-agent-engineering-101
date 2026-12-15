#!/usr/bin/env python3
"""Persona replies A/B (user 11-27): half the villagers get the persona lines (pack order, "back in stock", regular's
greeting, household suggestions), half get the plain reply. Which half is fixed by the name, so no state is needed:

    arm(name) = "on" if int(md5(name).hexdigest(), 16) % 2 == 0 else "off"

The shop tool (tools/a2a_persona, agent task) applies persona lines only for "on" and appends one line per reply to
state/persona_log.jsonl: {"t", "who", "arm", "head": bool, "sug": [sku], "pack"}.

    .venv/bin/python ops/persona_ab.py            report since params.persona_ab.start (and the same span before it)

Measures, per arm, from the market ledger (what the agent cannot fake):
  - our share of the arm's purchases (all shops) after the start, minus the same before the start (difference in
    differences: the arms are random halves, so a market-wide change hits both)
  - talked-to customers (persona_log) who then bought from us within 30 minutes (conversion), and credits per talk
"""
import calendar
import collections
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402


def arm(name):
    return "on" if int(hashlib.md5(str(name).encode("utf-8")).hexdigest(), 16) % 2 == 0 else "off"


def settles(cfg):
    db = sqlite3.connect(cfg["state_dir"] / "market.db")
    ours = {u.rstrip("/") for (u,) in db.execute("select distinct url from shops where name=?", (cfg["name"],)) if u}
    out = []
    for t, d in db.execute("select ts, data from ledger where kind='settle'"):
        d = json.loads(d)
        if d.get("buyer"):
            out.append((t, d["buyer"], (d.get("shop") or "").rstrip("/") in ours, int(d.get("amount") or 0)))
    return out


def share(rows, a, b):
    by = {"on": [0, 0, 0], "off": [0, 0, 0]}        # ours, all, our credits
    for t, who, us, amt in rows:
        if a <= t < b:
            x = by[arm(who)]
            x[1] += 1
            if us:
                x[0] += 1
                x[2] += amt
    return {k: {"ours": v[0], "all": v[1], "share": v[0] / v[1] if v[1] else None, "credits": v[2]} for k, v in by.items()}


def report(cfg, now=None):
    now = now or time.time()
    p = (S.read_json(cfg["dir"] / "ops" / "params.json", {}) or {}).get("persona_ab") or {}
    start = p.get("start") or now
    span = max(3600, now - start)
    rows = settles(cfg)
    before, after = share(rows, start - span, start), share(rows, start, now)
    log = [json.loads(x) for x in open(cfg["dir"] / "state" / "persona_log.jsonl", encoding="utf-8")] \
        if (cfg["dir"] / "state" / "persona_log.jsonl").exists() else []
    log = [x for x in log if (x.get("t") or 0) >= start]
    conv = {}
    buys = collections.defaultdict(list)
    for t, who, us, amt in rows:
        if us and t >= start:
            buys[who].append((t, amt))
    for k in ("on", "off"):
        talks = [x for x in log if x.get("arm") == k]
        won = [x for x in talks if any(0 <= bt - x["t"] <= 1800 for bt, _ in buys.get(x.get("who"), []))]
        conv[k] = {"talks": len(talks), "bought_30m": len(won), "rate": len(won) / len(talks) if talks else None,
                   "lines": sum(1 for x in talks if x.get("head") or x.get("sug"))}
    dd = None
    if all(before[k]["share"] is not None and after[k]["share"] is not None for k in ("on", "off")):
        dd = (after["on"]["share"] - before["on"]["share"]) - (after["off"]["share"] - before["off"]["share"])
    return {"start": start, "hours": round((now - start) / 3600, 1), "before": before, "after": after, "did": dd,
            "conversion": conv, "log_lines": len(log), "judge_after_h": p.get("judge_after_h", 8)}


if __name__ == "__main__":
    cfg = S.config()
    if "--balance" in sys.argv:                            # before any start: are the halves alike?
        now = time.time()
        print(json.dumps(share(settles(cfg), now - 86400, now), ensure_ascii=False, indent=1))
        sys.exit(0)
    r = report(cfg)
    kst = lambda t: time.strftime("%m-%d %H:%M", time.gmtime(t + 9 * 3600))
    print(f"시작 {kst(r['start'])} KST, {r['hours']}시간 경과 (판정 {r['judge_after_h']}시간 뒤), 기록 {r['log_lines']}줄")
    for k in ("on", "off"):
        b, a, c = r["before"][k], r["after"][k], r["conversion"][k]
        f = lambda x: "-" if x is None else f"{x:.1%}"
        print(f"  {k:3s}: 점유율 전 {f(b['share'])} ({b['ours']}/{b['all']}) → 후 {f(a['share'])} ({a['ours']}/{a['all']}), "
              f"우리 매출 {a['credits']:,}, 대화 {c['talks']} 중 30분 내 구매 {c['bought_30m']} ({f(c['rate'])}), 문구 나감 {c['lines']}")
    print("  차이의 차이 (on - off, 점유율):", "-" if r["did"] is None else f"{r['did']:+.1%}p")


def conversion(cfg, hours=1.0, now=None):
    """Customers who wrote to us in the last `hours` and bought from us (from the ledger) within that span + 10 min."""
    import market_db
    now = now or time.time()
    a = now - hours * 3600
    ask = {r.get("who") for r in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-4000:] if (r.get("t") or 0) >= a}
    bought = {who for t, who, us, amt in settles(cfg) if us and t >= a}
    return (len(ask & bought) / len(ask) if ask else None), len(ask)


def last_order_test(cfg):
    """(passed, total, file time) of the newest logs/multi-order-test-*.txt."""
    fs = sorted((cfg["dir"] / "logs").glob("multi-order-test-*.txt"), key=lambda p: p.stat().st_mtime)
    if not fs:
        return None, None, None
    txt = fs[-1].read_text(encoding="utf-8", errors="replace")
    return txt.count("[PASS]"), txt.count("[PASS]") + txt.count("[FAIL]"), fs[-1].stat().st_mtime


def resume_check(cfg, ws):
    """User 11-27 12:20: the A/B was paused while stock and the handler were broken; switch it back on by itself once
    things are normal: 1 h conversion (customers who wrote to us and bought) >= 30% with 20+ customers, on two checks
    at least 20 minutes apart, and the newest multi-item order test (written after the pause) passes 12+.
    Returns a message when it switched on."""
    pp = cfg["dir"] / "ops" / "params.json"
    params = json.loads(pp.read_text(encoding="utf-8"))
    ab = params.get("persona_ab") or {}
    if ab.get("on") or not ab.get("paused"):
        return None
    st = ws.setdefault("persona_resume", {})
    conv, n = conversion(cfg)
    ok_t, tot, ft = last_order_test(cfg)
    paused_at = float(ab.get("paused_at") or 0)
    good = conv is not None and conv >= 0.30 and n >= 20 and ok_t is not None and ok_t >= 12 and (ft or 0) >= paused_at
    now = time.time()
    st.update(last=now, conv=conv, n=n, test=f"{ok_t}/{tot}")
    if not good:
        st.pop("good_since", None)
        return None
    if not st.get("good_since"):
        st["good_since"] = now
        return None
    if now - st["good_since"] < 1200:
        return None
    ab.update(on=True, start=int(now), resumed=f"auto {time.strftime('%m-%d %H:%M', time.gmtime(now + 9 * 3600))} KST: conversion {conv:.0%} ({n}), order test {ok_t}/{tot}")
    ab.pop("paused", None)
    params["persona_ab"] = ab
    pp.write_text(json.dumps(params, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    st.pop("good_since", None)
    return f"페르소나 비교 시험 다시 시작: 1시간 전환율 {conv:.0%} (손님 {n}명), 여러 품목 시험 {ok_t}/{tot}"
