#!/usr/bin/env python3
"""restock_watch.py: what came back on the shelf, and who was waiting for it (diagnosis GOLMOK-3T8 A2/A3, owner 11-29).

The market's own reference shop (골목상회) calls customers back when a missing item comes in. Ours: every five minutes
(hq/lifeline.py) this compares the A/B lots on the shelf (app/live.json) with the last look. A SKU that had no A/B unit and
has one now is a restock. The customers who asked us for it in the last 24 hours and got 'missing' (data/visits.jsonl,
judged by the product dictionary) are its waiting list, three names at most. deskops' five-minute post leads with it.

Writes hq/restock.json: {"ts", "items": [{"sku", "name", "grade", "names", "since"}]}; an item stays 30 minutes or until
a post carried it (data/book.jsonl forum_post with "restock" naming the SKU). Code only, no model, no market call.
"""
import json, sys, time
from pathlib import Path

HOLD = 1800                     # an announcement waits for a post at most this long
WAIT = 24 * 3600                # who asked within this many seconds is on the list
NOT_CUSTOMERS = ("test", "운영자-점검", "서명-점검", "사장님", "본사-SCM", "본사-게시", "golden", "None", "")


def jl(p, n=None):
    try: rows = [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError): return []
    return rows[-n:] if n else rows


def ab_skus(stock, d, sku_of):
    """{sku: (name, grade)} of the A/B lots on the shelf."""
    out = {}
    for x in stock:
        if x.get("grade") in ("A", "B") and (x.get("count") or 0) > 0 and not x.get("clear"):
            k = sku_of(d, x.get("name"))
            if k and k not in out: out[k] = (x["name"], x["grade"])
    return out


def waiting(visits, sku, d, fits, now):
    """Up to three customers (their full id: the care note needs it; the post shows the first part) told 'missing' for this SKU's product in the last 24 hours."""
    names = []
    for v in reversed(visits):
        if v.get("ts", 0) < now - WAIT: break
        who = str(v.get("from") or "")
        if who in NOT_CUSTOMERS or who.startswith(("guest-", "golden")): continue
        if any(fits(d, m, sku) == "yes" for m in v.get("missing") or []):
            if all(who.split("-")[0] != n.split("-")[0] for n in names): names.append(who)
        if len(names) == 3: break
    return names


def step(prev_ab, now_ab, items, visits, posted, d, fits, now):
    """Pure: the new item list. prev_ab/now_ab {sku: (name, grade)}; posted: SKUs a post already carried."""
    items = [i for i in items if i["sku"] not in posted and now - i["since"] < HOLD and i["sku"] in now_ab]
    have = {i["sku"] for i in items}
    for sku, (name, grade) in now_ab.items():
        if sku not in prev_ab and sku not in have:
            items.append({"sku": sku, "name": name, "grade": grade, "names": waiting(visits, sku, d, fits, now), "since": now})
    return items


def run(root, now=None):
    root, now = Path(root), now or time.time()
    sys.path.insert(0, str(root / "hq"))
    import product_dict as pd
    try:
        d = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))
        stock = json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", [])
    except (OSError, ValueError):
        return
    p = root / "hq" / "restock.json"
    try: st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    now_ab = ab_skus(stock, d, pd.sku_of)
    if "ab" not in st:                                     # first look: nothing counts as a restock yet
        st = {"ts": int(now), "ab": sorted(now_ab), "items": []}
        p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8"); return st
    posted = {s for r in jl(root / "data" / "book.jsonl", 400) if r.get("type") == "forum_post" for s in (r.get("restock") or [])}
    visits = jl(root / "data" / "visits.jsonl", 3000)
    items = step({k: None for k in st.get("ab", [])}, now_ab, st.get("items", []), visits, posted, d, pd.fits, now)
    st = {"ts": int(now), "ab": sorted(now_ab), "items": items}
    p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return st


def selftest():
    d = {"skus": {"G1": {"families": ["두부"], "group": []}, "G2": {"families": ["계란"], "group": []}}}
    fits = lambda d_, word, sku: "yes" if any(f in word for f in d_["skus"][sku]["families"]) else "no"
    V = [{"ts": 100, "from": "김철수-1a2b", "missing": ["찌개용 두부"]},
         {"ts": 200, "from": "golden-x", "missing": ["두부"]},                  # not a customer
         {"ts": 300, "from": "이영희-3c4d", "missing": ["두부 300g"]},
         {"ts": 400, "from": "박민수-5e6f", "missing": ["계란"]}]
    items = step({"G2": None}, {"G1": ("실큰두부", "B"), "G2": ("계란", "A")}, [], V, set(), d, fits, 1000)
    assert [i["sku"] for i in items] == ["G1"] and items[0]["names"] == ["이영희-3c4d", "김철수-1a2b"], items   # eggs never left the shelf
    both = {"G1": ("실큰두부", "B"), "G2": ("계란", "A")}
    assert step(both, both, items, V, {"G1"}, d, fits, 1100) == []             # a post carried it
    assert step(both, both, items, V, set(), d, fits, 1000 + HOLD) == []        # no post within 30 minutes: given up
    assert step(both, {"G2": ("계란", "A")}, items, V, set(), d, fits, 1200) == []   # sold out again before the post: dropped
    old = [{"ts": 1, "from": "옛손님-0000", "missing": ["두부"]}]
    assert step({}, {"G1": ("두부", "B")}, [], old, set(), d, fits, 1 + WAIT + 10)[0]["names"] == []   # asked over a day ago
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv: selftest()
    elif "--dir" in sys.argv: print(json.dumps(run(sys.argv[sys.argv.index("--dir") + 1]), ensure_ascii=False)[:600])
