#!/usr/bin/env python3
"""Hold more of the market's best sellers than any rival (user 11-25 20:35: apply now).

    .venv/bin/python ops/depth.py          print the targets it would set (no write)

Why (11-25, last 10 h, the 6 best-selling SKUs, 10-minute snapshots of /api/shops): when SUNGJINHO held more units of
a SKU than we did, we made 41% of that SKU's sales between us (330 sales); when we held more, 62% (34 sales). Customers
see every shop's stock per SKU and go where the item is plentiful. SUNGJINHO keeps 60 SKUs deep in the best sellers;
we kept 111 SKUs thin.

update() runs every 10 minutes (watch.py check_prices): for the TOP SKUs by market sales in 3 h, target = the largest
rival's units x OVER + EXTRA, at least what the market sells in 3 h x 0.4, at most CAP. It writes params.depth
{targets: {sku: units}, at}; the agent's restock buys fast lines up to max(its own need, the target), and the
self-check gives the fast-line budget what it takes to fill the gap (ops/selfcheck.py). Slow SKUs are not bought while
stock is over the ceiling, so the stock's cost moves into the best sellers instead of growing.
"""
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
TOP, OVER, EXTRA, CAP = 10, 1.1, 2, 70   # 11-26: 6 -> 10, rice/tofu/mackerel/coffee (7th-10th) went to SUNGJINHO


def targets(ctx):
    me = ctx.me
    sold3 = Counter(ctx.sku(d) for ts, w, d in ctx.settles if ts >= ctx.now - 3 * 3600 and ctx.sku(d))
    out = {}
    sellers = Counter((w, ctx.sku(d)) for ts, w, d in ctx.settles if ts >= ctx.now - 3 * 3600)
    for sku, n in sold3.most_common(TOP):
        # only rivals that actually sell this SKU (2+ in 3 h): choo-chu holds ~500 units and sells almost nothing
        rival = max((v.get(sku, 0) for k, v in ctx.shelf_now.items() if k != me and sellers[(k, sku)] >= 2), default=0)
        t = min(CAP, max(math.ceil(rival * OVER) + EXTRA, math.ceil(n * 0.4)))
        # 11-26 (investigator): two flounder SKUs expired for 70k and 63 stir-fried greens sat over target: food that
        # spoils within 24 h is held only to what we sell before it spoils (our 6-hour sales x shelf_hours / 6)
        hrs = (ctx.cat.get(sku) or (None,) * 5)[4]
        # 11-26 07:40 (user: cut spoilage; 24 h expired 342k = 9.5 % of cost sold): lots arrive with part of the life
        # gone, so food that keeps 48 h or less is held to what we sell in HALF its shelf life
        if hrs and hrs <= 48:
            ours6 = sum(1 for ts, w, d in ctx.settles if w == me and ts >= ctx.now - 6 * 3600 and ctx.sku(d) == sku)
            t = min(t, max(2, math.ceil(ours6 * (hrs / 2) / 6)))
        out[sku] = int(t)
    return out


def update(cfg, ctx=None, dry=False):
    import detect
    c = ctx or detect.Ctx(cfg)
    new = targets(c)
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    old = (params.get("depth") or {}).get("targets") or {}
    # 11-26 owner: small A/B dairy holdings (customers asked for milk, soy milk, yogurt and got C only). The owner's
    # fixed extras (depth.extra {sku: units}) join the targets; restock buys targets furthest below first.
    extra = (params.get("depth") or {}).get("extra") or {}
    for s, q in extra.items():
        if isinstance(q, int) and q > 0:
            new[s] = max(new.get(s, 0), q)
    # 11-26 18:30 KST (share fell to 0% in an hour): 41 eggs met the target of 43, so restock bought no fresh eggs, while
    # 30 of them had under a day left and the handler offered "C grade, 0 h left" first. Units of food that keeps a week
    # or less with under 35% of their life left do not count toward the target: the target grows by that many (up to
    # +30) and restock buys fresh units; the old ones are sold down by the clearance rules.
    try:
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        old_n = Counter()
        for u in inv:
            hrs = (c.cat.get(u.get("sku")) or (None,) * 5)[4]
            ex = u.get("expires_at")
            if hrs and hrs <= 168 and ex and (ex - time.time()) / 3600 < 0.35 * hrs:
                old_n[u.get("sku")] += 1
        for s, n in old_n.items():
            if s in new:
                new[s] = int(new[s] + min(8, n))     # user 11-26 19:00: small and often (was up to +30 at once)
    except Exception as e:  # noqa: BLE001
        print("depth old units", e)
    # 11-26 (user: why customers did not buy; 36 % of the 'did not buy here' posts were "none now, about 20 min to the next
    # lot"): a SKU asked for 3+ times in 6 h that we hold none of joins the targets with a small depth (2 if it spoils
    # within 48 h, else 3); restock buys targets furthest below first
    try:
        import market_db
        held = (c.shelf_now or {}).get(c.me) or {}
        asks = Counter()
        for x in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-3000:]:
            if x.get("t", 0) >= time.time() - 6 * 3600:
                for s in set(x.get("skus") or []):
                    asks[s] += 1
        nb = set((params.get("depth") or {}).get("no_buy") or [])
        for s, n in asks.most_common(12):
            if n >= 3 and not held.get(s) and s not in nb and s not in new:
                hrs = (c.cat.get(s) or (None,) * 5)[4]
                new[s] = 2 if hrs and hrs <= 48 else 3
    except Exception as e:  # noqa: BLE001
        print("depth asked", e)
    moved = set(new) != set(old) or any(abs(new[s] - old.get(s, 0)) >= 3 for s in new)
    if moved and not dry:
        params["depth"] = {"targets": new, "extra": extra, "at": int(time.time()), "_doc": "ops/depth.py: hold more of the best sellers than any rival; extra = the owner's fixed small holdings"}
        params["version"] = int(params.get("version") or 0) + 1
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(params, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"path": "depth.targets", "old": old, "new": new, "role": "depth", "ts": int(time.time()),
                                "why": "best sellers: hold more than the largest rival (x1.1 + 2)"}, ensure_ascii=False) + "\n")
    have = c.shelf_now.get(c.me, {})
    return {"targets": new, "have": {s: have.get(s, 0) for s in new}, "changed": moved}


if __name__ == "__main__":
    import detect
    cfg = S.config()
    c = detect.Ctx(cfg)
    r = update(cfg, c, dry=True)
    for s, t in r["targets"].items():
        print(s, c.name(s), "target", t, "have", r["have"][s])
