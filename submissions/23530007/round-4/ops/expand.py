#!/usr/bin/env python3
"""Grow the range a little at a time (user 11-27: "조금씩 야금야금 판매 물품 종류를 확장하자").

Every `every_h` hours one new SKU joins a trial: the food SKU the market sold most in the last 24 h that we do not
hold or sell, keeping at least `min_shelf_h` hours (long-life first: low spoilage risk), selling at least
`min_market_day` units a day, list price <= `max_list`, not held back by the owner. It enters params
depth.flow.expand (ops/depth.py keeps `expand_min` units and sizes it by sales). After `judge_h` hours the trial is
judged from the ledger: kept if we sold at least `keep_sold` units of it, else dropped (removed from expand and put in
depth.no_buy_owner so it is not retried). At most `max_trials` run at once. Long-life items first; once none is left,
`min_shelf_h` falls to 96 h (eggs-like) on its own.

State: params expand_trials {on, every_h, judge_h, ...} and state/expand.json {"trials": [{sku, name, start, status}]}.
    .venv/bin/python ops/expand.py          one step (watch runs it every round), prints what it did
"""
import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

DEF = {"on": True, "every_h": 2, "judge_h": 6, "keep_sold": 3, "max_trials": 3, "min_shelf_h": 168,
       "min_market_day": 5, "max_list": 30000}


def step(cfg, now=None):
    now = now or time.time()
    pp = OPS / "params.json"
    params = json.loads(pp.read_text(encoding="utf-8"))
    conf = {**DEF, **(params.get("expand_trials") or {})}
    if not conf.get("on"):
        return None
    sp = cfg["dir"] / "state" / "expand.json"
    st = S.read_json(sp, {}) or {}
    trials = st.setdefault("trials", [])
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        cat = {r[0]: (r[1], r[2], r[3], r[4]) for r in db.execute("select sku, name, kind, shelf_hours, list_price from catalog")}
        ours = {u.rstrip("/") for (u,) in db.execute("select distinct url from shops where name=?", (cfg["name"],)) if u}
        mkt, mine = Counter(), Counter()
        for t, d in db.execute("select ts, data from ledger where kind='settle' and ts>=?", (now - 86400,)):
            d = json.loads(d)
            if d.get("buyer") and d.get("sku"):
                mkt[d["sku"]] += 1
                if (d.get("shop") or "").rstrip("/") in ours:
                    mine[d["sku"]] += 1
        held = json.loads((db.execute("select stock from shops where name=? order by ts desc limit 1", (cfg["name"],)).fetchone() or ["{}"])[0])
        sold_since = {}
        for tr in trials:
            if tr.get("status") == "running":
                sold_since[tr["sku"]] = sum(1 for (d,) in db.execute("select data from ledger where kind='settle' and ts>=? and data like ?",
                                                                     (tr["start"], f'%{tr["sku"]}%'))
                                            if json.loads(d).get("sku") == tr["sku"] and (json.loads(d).get("shop") or "").rstrip("/") in ours)
    finally:
        db.close()
    dp = params.setdefault("depth", {})
    fl = dp.setdefault("flow", {})
    exp = fl.setdefault("expand", [])
    nbo = dp.setdefault("no_buy_owner", [])
    did = []
    for tr in trials:                                  # judge trials that have run long enough
        if tr.get("status") != "running" or now - tr["start"] < conf["judge_h"] * 3600:
            continue
        n = sold_since.get(tr["sku"], 0)
        tr.update(judged=int(now), sold=n, status="kept" if n >= conf["keep_sold"] else "dropped")
        if tr["status"] == "dropped":
            if tr["sku"] in exp:
                exp.remove(tr["sku"])
            if tr["sku"] not in nbo:
                nbo.append(tr["sku"])
        did.append(f"{tr['name'][:20]}: {conf['judge_h']}시간 {n}개 판매 → {'유지' if tr['status'] == 'kept' else '중단'}")
    running = [t for t in trials if t.get("status") == "running"]
    last = max([t["start"] for t in trials] or [0])
    if len(running) < conf["max_trials"] and now - last >= conf["every_h"] * 3600:
        tried = {t["sku"] for t in trials}
        excl = set(exp) | set(nbo) | set((dp.get("targets") or {})) | tried

        def pick(min_h):
            for s, n in mkt.most_common(300):
                name, kind, sh, lp = cat.get(s) or (None, None, None, None)
                if (kind == "food" and s not in excl and not held.get(s) and not mine.get(s) and n >= conf["min_market_day"]
                        and (lp or 0) <= conf["max_list"] and (sh or 0) >= min_h):
                    return s, n
            return None, 0
        s, n = pick(conf["min_shelf_h"])
        if not s:
            s, n = pick(96)
        if s:
            trials.append({"sku": s, "name": cat[s][0], "start": int(now), "status": "running", "market_day": n,
                           "shelf_h": cat[s][2], "list": cat[s][3]})
            exp.append(s)
            did.append(f"새 품목 시험: {cat[s][0][:24]} (시장 하루 {n}개, 유통 {cat[s][2]}h)")
    if did:
        pp.write_text(json.dumps(params, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    st["at"] = int(now)
    sp.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return did


if __name__ == "__main__":
    print(step(S.config()))
