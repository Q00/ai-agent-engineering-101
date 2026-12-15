#!/usr/bin/env python3
"""What-if for the board composite (user 11-26 21:10 KST "전략을 최적화 해줘"): our model score and model place under
a scenario, against every other ranked shop as of the latest board snapshot (optionally moved by their own trend).

score = sum_k w_k x percentile_k (ops/board_model.py: items turned so that higher is better, weights >= 0 summing to 1,
taken from state_dir/board_model.json "weights_all"). Percentiles are recomputed among all ranked shops with our row
changed, so a change only counts as far as it passes other shops.

  .venv/bin/python ops/strategy_sim.py                          now: score, model place, every weighted item
  .venv/bin/python ops/strategy_sim.py --set stock_cost=600000 --add cash=150000 --scale deals_6h=0.9
  .venv/bin/python ops/strategy_sim.py --hours 3 --rates sales_h=25,price=2400,cogs=1700,buy_h=40000,lots_h=3 --trend
  .venv/bin/python ops/strategy_sim.py --sweep stock_cost=200000:1600000:200000
  .venv/bin/python ops/strategy_sim.py --sensitivity            what passing one more shop on each item takes
  add --json for machine-readable output.

--rates (per hour, ours): sales_h deals, price average paid per deal, cogs average unit cost per deal, buy_h restock
spend, units_h units bought (default buy_h / cogs), lots_h lots, expire_h cost expired. --hours H moves our row H hours
ahead with them: cash += H(sales_h(0.99 price - 210) - buy_h); stock_cost += H(buy_h - sales_h cogs - expire_h); supply,
lots, gross_profit, revenue, expired grow; deals_6h/24h and rev_6h roll (the old rate drops out, the new one comes in).
--trend moves every other shop by its own slope over the last 3 h of snapshots (level items only; windowed items stay).
Derived items are recomputed after any change: networth = cash + stock_cost; return_on_supply = (networth - 5e6) /
max(supply, 1e4); margin = gross_profit / revenue. Read-only: it writes nothing.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import board_model as B  # noqa: E402
import status as S  # noqa: E402

LEVEL = ("cash", "stock_cost", "supply", "lots", "gross_profit", "revenue", "expired", "customers", "grade_c", "shelf")
KO = {"cash": "현금", "networth": "순자산", "stock_cost": "재고 원가", "lots": "입고 횟수(누적)", "shelf": "진열 수",
      "supply": "매입액(누적)", "expired": "폐기 원가(누적, 음수)", "return_on_supply": "매입 대비 수익률",
      "deals_24h": "24시간 거래", "deals_6h": "6시간 거래", "rev_6h": "6시간 매출", "gross_profit": "총이익(누적)",
      "grade_c": "C등급 판매(누적, 음수)", "customers": "손님 수", "alive": "영업 중", "margin": "이익률",
      "price_to_list": "정가 대비 가격", "own_dislikes": "포럼 비추천(음수)", "neg": "부정 언급(음수)"}


def load(cfg):
    rows = B.features(cfg)
    snaps = sorted({r["snap"] for r in rows})
    m = S.read_json(cfg["state_dir"] / "board_model.json", {}) or {}
    w = {k: float(v) for k, v in (m.get("weights_all") or {}).items() if float(v) > 0}
    if not w:
        raise SystemExit("state_dir/board_model.json has no weights_all: run ops/board_model.py --write first")
    return rows, snaps, w


def derive(r):
    r["networth"] = r["cash"] + r["stock_cost"]
    r["return_on_supply"] = (r["networth"] - 5e6) / max(r["supply"], 1e4)
    r["margin"] = r["gross_profit"] / r["revenue"] if r.get("revenue") else 0.0
    return r


def trend(rows, snaps, hours, now_snap):
    """Every shop's slope per hour of the LEVEL items over the last ~3 h of snapshots."""
    t_now = next(r["ts"] for r in rows if r["snap"] == now_snap)
    old = [s for s in snaps if next(r["ts"] for r in rows if r["snap"] == s) <= t_now - 3 * 3600]
    if not old:
        return {}
    s0 = old[-1]
    t0 = next(r["ts"] for r in rows if r["snap"] == s0)
    a = {r["name"]: r for r in rows if r["snap"] == s0}
    out = {}
    for r in rows:
        if r["snap"] != now_snap or r["name"] not in a:
            continue
        dt = max((t_now - t0) / 3600, 0.1)
        out[r["name"]] = {k: (r[k] - a[r["name"]][k]) / dt * hours for k in LEVEL if k in r}
    return out


def project(me, hours, rates):
    """Our row H hours ahead at the given hourly rates (see the module text)."""
    if not hours:
        return me
    r = dict(me)
    s, p, c = rates.get("sales_h", 0.0), rates.get("price", 0.0), rates.get("cogs", 0.0)
    buy, ex = rates.get("buy_h", 0.0), rates.get("expire_h", 0.0)
    units = rates.get("units_h", buy / c if c else 0.0)
    net = 0.99 * p - 210
    r["cash"] += hours * (s * net - buy)
    r["stock_cost"] = max(0.0, r["stock_cost"] + hours * (buy - s * c - ex))
    r["supply"] += hours * buy
    r["lots"] += hours * rates.get("lots_h", 0.0)
    r["gross_profit"] += hours * s * (net - c)
    r["revenue"] += hours * s * p
    r["expired"] -= hours * ex
    r["shelf"] = max(0.0, r["shelf"] + hours * (units - s - (ex / c if c else 0.0)))
    for key, win in (("deals_6h", 6), ("deals_24h", 24)):
        f = min(hours / win, 1.0)
        r[key] = r[key] * (1 - f) + s * min(hours, win)
    f = min(hours / 6, 1.0)
    r["rev_6h"] = r["rev_6h"] * (1 - f) + s * p * min(hours, 6)
    return r


def apply(me, sets, adds, scales):
    r = dict(me)
    for k, v in sets.items():
        r[k] = v
    for k, v in adds.items():
        r[k] = r.get(k, 0.0) + v
    for k, v in scales.items():
        r[k] = r.get(k, 0.0) * v
    return r


def score(rows_now, me_new, w, name):
    """Scores of every shop with our row replaced; returns (our score, our model place, {name: score}, P, feats)."""
    rs = [derive(dict(me_new)) if r["name"] == name else r for r in rows_now]
    feats = [k for k in w if k in rs[0]]
    P = B.pct_matrix([dict(r, **{k: B.ORIENT[k] * r[k] for k in feats}) for r in rs], feats)
    wv = np.array([w[k] for k in feats])
    sc = P @ wv
    i = next(j for j, r in enumerate(rs) if r["name"] == name)
    return float(sc[i]), int(1 + (sc > sc[i]).sum()), {r["name"]: float(sc[j]) for j, r in enumerate(rs)}, P[i], feats


def kv(text, cast=float):
    out = {}
    for part in (text or "").split(","):
        if part.strip():
            k, v = part.split("=", 1)
            out[k.strip()] = cast(v)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", action="append", default=[], help="item=value (our raw value)")
    ap.add_argument("--add", action="append", default=[], help="item=delta")
    ap.add_argument("--scale", action="append", default=[], help="item=factor")
    ap.add_argument("--hours", type=float, default=0.0)
    ap.add_argument("--rates", default="", help="sales_h=..,price=..,cogs=..,buy_h=..,units_h=..,lots_h=..,expire_h=..")
    ap.add_argument("--trend", action="store_true", help="move the other shops by their own last-3h slope too")
    ap.add_argument("--sweep", default="", help="item=start:stop:step")
    ap.add_argument("--sensitivity", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    name = cfg["name"]
    rows, snaps, w = load(cfg)
    now_snap = snaps[-1]
    now = [r for r in rows if r["snap"] == now_snap]
    me0 = next(r for r in now if r["name"] == name)
    if a.trend and a.hours:
        tr = trend(rows, snaps, a.hours, now_snap)
        now = [derive({**r, **{k: r[k] + tr.get(r["name"], {}).get(k, 0.0) for k in LEVEL if k in r}}) if r["name"] != name else r
               for r in now]
    base_s, base_p, base_all, base_P, feats = score(now, me0, w, name)
    sets = {}
    adds = {}
    scales = {}
    for x in a.set:
        sets.update(kv(x))
    for x in a.add:
        adds.update(kv(x))
    for x in a.scale:
        scales.update(kv(x))
    me = apply(project(me0, a.hours, kv(a.rates)), sets, adds, scales)
    s1, p1, all1, P1, _ = score(now, me, w, name)
    order = sorted(all1.items(), key=lambda t: -t[1])
    out = {"snapshot_ts": me0["ts"], "board_rank_now": me0["rank"], "model_place_now": base_p, "score_now": round(base_s, 4),
           "model_place": p1, "score": round(s1, 4), "top": [(n, round(v, 4)) for n, v in order[:6]],
           "items": [{"item": k, "ko": KO.get(k, k), "w": w[k], "ours_now": round(float(me0.get(k, 0)), 3),
                      "ours": round(float(derive(dict(me)).get(k, 0)), 3), "pct_now": round(float(base_P[j]), 3),
                      "pct": round(float(P1[j]), 3), "score_change": round(float(w[k] * (P1[j] - base_P[j])), 4)}
                     for j, k in enumerate(feats)]}
    # the hidden term (11-26 21:15: the model put us 1st while the board said 3rd): board rank next to model place
    mp = {n: i + 1 for i, (n, _) in enumerate(sorted(base_all.items(), key=lambda t: -t[1]))}
    out["board_vs_model"] = [{"name": r["name"], "board_rank": r["rank"], "model_place_now": mp[r["name"]],
                              "score_now": round(base_all[r["name"]], 4), "hours_since_join": round(r.get("hours", 0), 1)}
                             for r in sorted(now, key=lambda r: r["rank"])[:8]]
    if a.sweep:
        k, rng = a.sweep.split("=", 1)
        lo, hi, st = (float(x) for x in rng.split(":"))
        out["sweep"] = []
        v = lo
        while v <= hi + 1e-9:
            s_, p_, _, _, _ = score(now, dict(me, **{k: v}), w, name)
            out["sweep"].append({"value": v, "score": round(s_, 4), "place": p_})
            v += st
    if a.sensitivity:
        n = len(now)
        sens = []
        above = [(nm, v) for nm, v in order if v > s1]
        gap_up = (above[-1][1] - s1) if above else 0.0
        for j, k in enumerate(feats):
            ori = B.ORIENT[k]
            mine = ori * float(derive(dict(me)).get(k, 0))
            others = sorted(ori * float(r[k]) for r in now if r["name"] != name)
            nxt = next((v for v in others if v > mine), None)       # the next shop to pass on this item
            step = w[k] / max(n - 1, 1)                             # score gained per shop passed (about)
            sens.append({"item": k, "ko": KO.get(k, k), "w": w[k], "pct": round(float(P1[j]), 3),
                         "to_pass_next": None if nxt is None else round(ori * (nxt - mine) + (1e-6 if ori > 0 else -1e-6), 2),
                         "score_per_shop_passed": round(step, 4),
                         "shops_to_pass_for_next_place": None if not gap_up else int(np.ceil(gap_up / step)) if step else None,
                         "shops_left_to_pass": sum(1 for v in others if v > mine)})
        out["gap_to_next_place"] = round(gap_up, 4)
        out["sensitivity"] = sorted(sens, key=lambda x: -x["score_per_shop_passed"])
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    print(f"board rank now {out['board_rank_now']} · model place now {out['model_place_now']} (score {out['score_now']}) "
          f"-> scenario: model place {p1} (score {out['score']})")
    print("model top:", ", ".join(f"{n} {v}" for n, v in out["top"]))
    print("board vs model (now):", ", ".join(f"{x['board_rank']}.{x['name']} (model {x['model_place_now']}, {x['hours_since_join']}h)"
                                             for x in out["board_vs_model"]))
    for it in sorted(out["items"], key=lambda x: -x["w"]):
        ch = f"  {it['score_change']:+.4f}" if it["score_change"] else ""
        print(f"  {it['ko']:<18} w {it['w']:.3f}  ours {it['ours_now']:>14,.1f} -> {it['ours']:>14,.1f}  pct {it['pct_now']:.2f} -> {it['pct']:.2f}{ch}")
    for x in out.get("sweep") or []:
        print(f"  sweep {x['value']:>14,.0f}: score {x['score']}  place {x['place']}")
    if a.sensitivity:
        print(f"gap to the next place: {out['gap_to_next_place']}")
        for x in out["sensitivity"]:
            print(f"  {x['ko']:<18} +{x['score_per_shop_passed']:.4f}/shop passed · next shop at {x['to_pass_next']} · "
                  f"{x['shops_left_to_pass']} shops left above us on this item")


if __name__ == "__main__":
    main()
