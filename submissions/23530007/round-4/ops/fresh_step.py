"""Fresh-line buying bar that walks down to the no-leftover point and keeps re-measuring it.

Owner 12-12 02:45 KST: "예상치까지 서서히 늘려가며 매입하다가, 가까워지면 더 천천히 늘리는 형식으로 가서 남지 않도록
조정하게 해줘. 늘리는 와중에서도 남지 않는 수를 계속 계산하는 거지."

Background (12-12 review): the tool buys a food unit only when it is at least 12 h from grade C (bar = .45 + 12 / shelf
hours). For the four 48-h lines (부추, 시금치, 쌈채소, 사과) a third of all quotes were B units under that bar, while the
units we did buy sold in 0.6-0.7 h (median), 89-100% within 3 h, none left over in 72 h; the lines stood empty 38-53% of
the time. So the bar can come down, as long as a unit still sells before it turns C.

Each run (params.fresh_step.every_min, 60), per line:
  safe_h   the no-leftover point measured now: max(floor_h, safety x p95 + pad_h, longest + pad_h) of the hours from
           purchase to sale of the units sold in the last 24 h (needs min_n sales, otherwise hold)
  step     cur_h moves gain (25%) of the gap to safe_h, at most max_step_h, at least min_step_h: fast when far, slower
           when near. If safe_h rose above cur_h (units sell slower now), cur_h goes up to it at once.
  guard    a unit of the line turned C / expired / sold as C since the last run, or more than cheap_max of the last
           12 h of sales (counted from an hour after the line got its own mark-down steps) went at or under cost:
           cur_h + back_h and no lowering for freeze_h hours.
  write    restock_lots.fresh_min.<sku> = .45 + cur_h / shelf hours (the SKU is listed in fresh_min_keep so ops/depth.py
           does not push it back to the 12 h bar) and clear.before_c.sku_steps.<sku>: at cost under min(6, .67 cur_h),
           x0.8 under min(3, .33 cur_h), x0.5 under min(1.5, .17 cur_h) hours to C.
The bar is lowered only once the price tool reads clear.before_c.sku_steps (task #570); with the global 12/6/3 h steps a
unit bought under 12 h to C would be sold at cost at once (simulated: profit of the four lines 24k -> 9k a day).

    .venv/bin/python ops/fresh_step.py            print what it would do (no change)
    .venv/bin/python ops/fresh_step.py run        do one step now
    .venv/bin/python ops/fresh_step.py reset      back to the 12 h bar and the global mark-down steps
"""
import json
import sqlite3
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
C_LINE = 0.45
DEFAULTS = {"on": True, "every_min": 60, "start_h": 12.0, "floor_h": 3.0, "gain": 0.25, "max_step_h": 1.5,
            "min_step_h": 0.25, "safety": 1.5, "pad_h": 1.0, "back_h": 2.0, "freeze_h": 6.0, "cheap_max": 0.2,
            "min_n": 10, "skus": []}


def conf(params):
    return dict(DEFAULTS, **{k: v for k, v in (params.get("fresh_step") or {}).items() if not str(k).startswith("_")})


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return 0.0
    i = (len(xs) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def tool_ready(cfg):
    """The live price tool reads clear.before_c.sku_steps (the newest state/a2a_price_v*.py that is not a backup)."""
    fs = [p for p in (cfg["dir"] / "state").glob("a2a_price_v*.py") if "_bak" not in p.name]
    fs += list((cfg["dir"] / "tools").glob("a2a_price*/logic.py"))
    live = sorted(fs, key=lambda p: p.stat().st_mtime)[-3:]
    return any("sku_steps" in p.read_text(encoding="utf-8", errors="replace") for p in live)


def observe(cfg, skus, now):
    """Per SKU: hours from purchase to sale of the units sold in the last 24 h, units that ended as C, sales at cost."""
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    shelf = {s: sh for s, sh in db.execute("select sku, shelf_hours from catalog") if s in skus}
    urls = {u for (u,) in db.execute("select distinct url from shops where name=?", (cfg["name"],))} | {cfg["name"]}
    buy = {}
    for ts, d in db.execute("select ts, data from ledger where kind='supply' and round>=4 and ts>=?", (now - 96 * 3600,)):
        j = json.loads(d)
        if j.get("sku") in skus and j.get("shop") in urls:
            us = j.get("units") or []
            for u in us:
                buy[u if isinstance(u, str) else u.get("unit")] = (ts, j["sku"], j.get("total", 0) / max(len(us), 1))
    gone = {}
    for ts, d in db.execute("select ts, data from ledger where kind='expire' and round>=4 and ts>=?", (now - 26 * 3600,)):
        j = json.loads(d)
        if j.get("shop") in urls:
            for u in j.get("units") or []:
                if u in buy:
                    gone[u] = ts
    db.close()
    out = {s: {"shelf": shelf.get(s), "tts": [], "left": [], "s12": [], "held": 0} for s in skus}
    sold = set()
    for line in open(cfg["dir"] / "state" / "sales_private.jsonl", encoding="utf-8"):
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get("kind") != "settle" or (j.get("ts") or 0) < now - 96 * 3600:
            continue
        for rr in (j.get("data") or {}).get("raw") or []:
            d = rr.get("data") or {}
            b = buy.get(d.get("unit"))
            if not b:
                continue
            sold.add(d["unit"])
            o = out[b[1]]
            if str(d.get("grade") or "")[:1] == "C":
                o["left"].append(j["ts"])
                continue
            if j["ts"] >= now - 24 * 3600:
                o["tts"].append((j["ts"] - b[0]) / 3600.0)
            if j["ts"] >= now - 12 * 3600:
                o["s12"].append((j["ts"], (d.get("amount") or 0) <= b[2] * 1.03))
    for u, ts in gone.items():
        if u not in sold:
            out[buy[u][1]]["left"].append(ts)
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    for u in inv:
        s = u.get("sku")
        if s in out and u.get("unit") in buy and u.get("unit") not in sold:
            sh, exp = out[s]["shelf"] or 0, float(u.get("expires_at") or 0)
            if sh and exp and (exp - now) / 3600.0 - C_LINE * sh <= 0:
                out[s]["left"].append(now)           # still on the shelf and already past the C line
            else:
                out[s]["held"] += 1
    return out


def steps_for(h):
    r = lambda x: round(x, 2)  # noqa: E731
    return [[r(min(6.0, 0.67 * h)), 1.0], [r(min(3.0, 0.33 * h)), 0.8], [r(min(1.5, 0.17 * h)), 0.5]]


def decide(cf, st, ob, ready, now):
    """-> (acts for params, log rows, new state)"""
    acts, rows = [], []
    for s in cf["skus"]:
        o = ob.get(s) or {}
        sh = o.get("shelf")
        if not sh:
            continue
        z = st.setdefault(s, {"cur_h": float(cf["start_h"]), "at": 0, "frozen_until": 0})
        cur = float(z["cur_h"])
        tts = o["tts"]
        n = len(tts)
        safe = max(float(cf["floor_h"]), cf["safety"] * pct(tts, 0.95) + cf["pad_h"], (max(tts) if tts else 0) + cf["pad_h"])
        left = sum(1 for t in o["left"] if t > (z.get("at") or now - 3600))
        # sales at or under cost count only from an hour after this line got its own mark-down steps: under the global
        # 12/6/3 h steps 22-25% of 쌈채소/시금치 already sold at cost (units drifting under 12 h), which is what this replaces
        s12 = [c for t, c in o["s12"] if z.get("since") and t > z["since"] + 3600]
        cheap = sum(s12) / len(s12) if len(s12) >= 8 else 0.0
        row = {"ts": int(now), "sku": s, "cur_h": round(cur, 2), "safe_h": round(safe, 2), "n": n, "p95": round(pct(tts, 0.95), 2),
               "max": round(max(tts), 2) if tts else None, "left": left, "cheap": round(cheap, 2), "held": o["held"]}
        new = cur
        if left or cheap > cf["cheap_max"]:
            new = min(float(cf["start_h"]), cur + cf["back_h"])
            z["frozen_until"] = now + cf["freeze_h"] * 3600
            row["act"] = "back: " + (f"{left} unit(s) ended as C" if left else f"{cheap:.0%} sold at or under cost")
        elif not ready:
            row["act"] = "hold: price tool does not read sku_steps yet"
        elif n < cf["min_n"]:
            row["act"] = f"hold: only {n} sales in 24 h"
        elif safe > cur:
            new = min(float(cf["start_h"]), safe)
            row["act"] = "up: units sell slower now"
        elif now < (z.get("frozen_until") or 0):
            row["act"] = "hold: frozen after a step back"
        elif cur - safe > 1e-6:
            gap = cur - safe
            new = cur - min(gap, max(cf["min_step_h"], min(cf["max_step_h"], cf["gain"] * gap)))
            row["act"] = "down"
        else:
            row["act"] = "hold: at the no-leftover point"
        new = round(new, 2)
        row["new_h"] = new
        z["at"] = now
        if abs(new - cur) > 1e-6 or (ready and z.get("written") != new):
            z["cur_h"] = new
            z["written"] = new
            z.setdefault("since", now)
            why = (f"fresh_step (owner 12-12 02:45 KST: walk the buying bar down to the no-leftover point, slower when near, "
                   f"re-measured every run): {row['act']}; hours to C {cur} -> {new}, no-leftover point now {row['safe_h']} h "
                   f"(24 h: {n} sold, p95 {row['p95']} h, longest {row['max']} h, ended as C {left}, at cost {cheap:.0%})")
            acts.append({"path": f"restock_lots.fresh_min.{s}", "value": round(min(0.80, C_LINE + new / sh), 3), "why": why})
            acts.append({"path": f"clear.before_c.sku_steps.{s}", "value": steps_for(new), "why": why})
        rows.append(row)
    return acts, rows, st


def run(cfg, do=False, now=None, force=False):
    now = now or time.time()
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    cf = conf(params)
    sp = Path(cfg["state_dir"]) / "fresh_step.json"
    st = S.read_json(sp, {}) or {}
    if not cf["on"] or not cf["skus"]:
        return {"skipped": "off"}
    if do and not force and now - (st.get("_at") or 0) < cf["every_min"] * 60:
        return {"skipped": "not due"}
    ready = tool_ready(cfg)
    ob = observe(cfg, set(cf["skus"]), now)
    lines = {k: v for k, v in st.items() if not k.startswith("_")}
    acts, rows, lines = decide(cf, json.loads(json.dumps(lines)), ob, ready, now)
    if do:
        keep = list((params.get("restock_lots") or {}).get("fresh_min_keep") or [])
        add = [s for s in cf["skus"] if s not in keep]
        if add and acts:
            acts.insert(0, {"path": "restock_lots.fresh_min_keep", "value": keep + add,
                            "why": "fresh_step lines: ops/depth.py must not push their bar back to the 12 h rule"})
        if acts:
            import strategy_loop
            strategy_loop.apply(cfg, acts, role="fresh_step")
        st = dict(lines, _at=now, _ready=ready)
        S.write_json_atomic(sp, st)
        with open(cfg["dir"] / "logs" / "fresh_step.jsonl", "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"ready": ready, "rows": rows, "acts": [a["path"] for a in acts], "done": bool(do)}


def reset(cfg):
    """Back to the 12 h bar and the global mark-down steps for every fresh_step line; the controller is switched off."""
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    cf = conf(params)
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    shelf = dict(db.execute("select sku, shelf_hours from catalog"))
    db.close()
    why = "fresh_step reset: back to the 12 h bar and the global before-C steps"
    acts = [{"path": "fresh_step.on", "value": False, "why": why}]
    keep = [s for s in (params.get("restock_lots") or {}).get("fresh_min_keep") or [] if s not in cf["skus"]]
    acts.append({"path": "restock_lots.fresh_min_keep", "value": keep, "why": why})
    for s in cf["skus"]:
        if shelf.get(s):
            acts.append({"path": f"restock_lots.fresh_min.{s}", "value": round(min(0.80, C_LINE + 12.0 / shelf[s]), 3), "why": why})
        if s in (((params.get("clear") or {}).get("before_c") or {}).get("sku_steps") or {}):
            acts.append({"path": f"clear.before_c.sku_steps.{s}", "__del__": True, "why": why})
    import strategy_loop
    strategy_loop.apply(cfg, acts, role="fresh_step")
    sp = Path(cfg["state_dir"]) / "fresh_step.json"
    if sp.exists():
        sp.unlink()
    return [a["path"] for a in acts]


if __name__ == "__main__":
    cfg_ = S.config()
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "reset":
        print(json.dumps(reset(cfg_), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(run(cfg_, do=(arg == "run"), force=True), ensure_ascii=False, indent=1))
