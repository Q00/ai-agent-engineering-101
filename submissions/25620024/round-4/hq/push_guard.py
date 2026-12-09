"""12-09 owner '승인' in the ops window (매출 확대안, via diagnosis): flag push_1209 in hq/flags.json turns on five changes in
marketing_prices.py and supply (stock line 220k, B cap +4% on fast sellers, a second quote after C on core lines, asked-for food
trials within 40k, qty-2 bundles up to 200k of stock). This guard turns the flag off by itself when any stop condition holds:
6 h conversion < 0.65, 6 h quoted margin < 15%, stock cost > 220k on 2 rows in a row, round cash < start - 100k.
State: hq/push_state.json {start_ts, start_cash, tripped, why}. No model; called by marketing_prices.py before each plan."""
import json, time
from pathlib import Path

FLAG = "push_1209"


def _rows(root, n=2):
    try: return [json.loads(l) for l in (Path(root) / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-n:]]
    except (OSError, ValueError): return []


def quoted_margin(root, now, hours=6):
    """Margin of the last 6 h quotes: 1 - cost / price (a proxy for what sold; quotes carry each unit's cost)."""
    p = c = 0
    try:
        for l in (Path(root) / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-8000:]:
            if '"type": "quote"' not in l: continue
            r = json.loads(l)
            if r.get("ts", 0) > now - hours * 3600 and r.get("cost") and r.get("price"): p += float(r["price"]); c += float(r["cost"])
    except (OSError, ValueError): return None
    return None if not p else 1 - c / p


def trips(rows, margin, start_cash):
    """-> the first stop condition that holds, else ''."""
    if not rows: return ""
    h6 = rows[-1].get("h6") or {}
    if h6.get("conversion") is not None and int(h6.get("visits") or 0) >= 20 and float(h6["conversion"]) < 0.65: return f"6h conversion {h6['conversion']} < 0.65"
    if margin is not None and margin < 0.15: return f"6h quoted margin {margin:.3f} < 0.15"
    if len(rows) >= 2 and all(float((r.get("h6") or {}).get("inv_cost") or 0) > 220000 for r in rows[-2:]): return "stock cost > 220k on 2 rows in a row"
    cash = (rows[-1].get("h6") or {}).get("cash_net_round")
    if start_cash is not None and cash is not None and float(cash) < float(start_cash) - 100000: return f"round cash {int(cash):,} < start {int(start_cash):,} - 100k"
    return ""


assert trips([{"h6": {"conversion": 0.6, "visits": 30}}], 0.2, None).startswith("6h conversion")
assert trips([{"h6": {"conversion": 0.8, "visits": 30}}], 0.12, None).startswith("6h quoted margin")
assert trips([{"h6": {"inv_cost": 230000}}, {"h6": {"inv_cost": 225000}}], 0.2, None).startswith("stock cost")
assert trips([{"h6": {"inv_cost": 210000}}, {"h6": {"inv_cost": 225000}}], 0.2, None) == ""
assert trips([{"h6": {"cash_net_round": 500000}}], 0.2, 650000).startswith("round cash") and trips([{"h6": {"cash_net_round": 600000}}], 0.2, 650000) == ""


def active(root, now=None):
    """True while the flag is on and no stop condition held; turns the flag off (and says why) the first time one holds."""
    root, now = Path(root), now or time.time()
    fp, sp = root / "hq" / "flags.json", root / "hq" / "push_state.json"
    try: flags = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, ValueError): return False
    if flags.get(FLAG) is not True: return False
    try: st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    rows = _rows(root)
    if not st.get("start_ts"):
        st = {"start_ts": int(now), "start_cash": (rows[-1].get("h6") or {}).get("cash_net_round") if rows else None}
    if st.get("tripped"): return False
    why = trips(rows, quoted_margin(root, now), st.get("start_cash"))
    if why:
        st.update(tripped=int(now), why=why); flags[FLAG] = False
        fp.write_text(json.dumps(flags, ensure_ascii=False), encoding="utf-8")
        with open(root / "hq" / "incidents.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "kind": "push_stopped",
                                "what": why, "action": "push_1209 off: stock line, B cap, C second quote, trials, bundles back to before", "result": "owner told"}, ensure_ascii=False) + "\n")
    sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return not why
