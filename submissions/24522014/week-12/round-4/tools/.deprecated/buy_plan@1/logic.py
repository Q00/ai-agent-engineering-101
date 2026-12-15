import time
import statistics
import httpx


def _items(d):
    if isinstance(d, list):
        return d
    if not isinstance(d, dict):
        return []
    for k in ("items", "entries", "units", "catalog", "data"):
        if isinstance(d.get(k), list):
            return d[k]
    return []


def plan(entries, catalog, units, now):
    sold = {}
    amts = {}
    sup = {}
    for e in entries:
        ts = int(e.get("ts") or e.get("time") or 0)
        typ = e.get("type") or e.get("kind") or ""
        data = e.get("data") or {}
        if typ == "settle" and ts >= now - 4 * 3600:
            sku = data.get("sku")
            amt = data.get("amount")
            if sku and amt is not None:
                sold[sku] = sold.get(sku, 0) + 1
                amts.setdefault(sku, []).append(int(amt))
        if typ == "supply":
            sku = data.get("sku")
            tot = data.get("total")
            q = data.get("qty")
            if sku and tot and q:
                sup.setdefault(sku, []).append(int(tot) / int(q))
    foods = {c.get("sku"): c for c in catalog if c.get("kind") == "food"}
    cnt = {}
    for u in units:
        if not u.get("expired"):
            s = u.get("sku")
            cnt[s] = cnt.get(s, 0) + 1
    out = []
    for sku, n in sold.items():
        if n < 2 or sku not in foods or sku not in sup or sku not in amts:
            continue
        m = statistics.median(amts[sku])
        mx = int((m * 0.99 - 210) / 1.1)
        if mx <= 0:
            continue
        cost = statistics.median(sup[sku])
        if cost > mx:
            continue
        if cnt.get(sku, 0) >= 2:
            continue
        score = n * max(300, m * 0.99 - 210 - cost)
        out.append({"sku": sku, "name": str(foods[sku].get("name", ""))[:12], "max_unit_cost": mx, "sold": n, "median": m, "score": score})
    out.sort(key=lambda x: -x["score"])
    for x in out:
        del x["score"]
    return out[:15]


def run(args, kit):
    if kit.testing and isinstance(args, dict) and args.get("fixture"):
        fx = args["fixture"]
        return {"plan": plan(fx["entries"], fx["catalog"], fx["units"], fx["now"])}
    now = int(time.time())
    c = httpx.Client(base_url=kit.market, timeout=20, headers={"authorization": "Bearer " + kit.token("shop")})
    entries = []
    after = 0
    for _ in range(40):
        r = c.get("/api/ledger", params={"after": after, "limit": 500})
        r.raise_for_status()
        items = _items(r.json())
        if not items:
            break
        last = after
        for e in items:
            entries.append(e)
            seq = e.get("seq") or e.get("id") or 0
            try:
                last = max(last, int(seq))
            except (TypeError, ValueError):
                pass
        if last == after or len(items) < 500:
            break
        after = last
    r = c.get("/api/catalog")
    r.raise_for_status()
    catalog = _items(r.json())
    r = c.get("/api/inventory")
    r.raise_for_status()
    units = _items(r.json())
    return {"plan": plan(entries, catalog, units, now)}
