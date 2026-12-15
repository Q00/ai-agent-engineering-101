import concurrent.futures as cf
import httpx

PATHS = {
    "restock": "/api/restock",
    "village": "/api/village",
    "ledger": "/api/ledger?after=-300",
    "supply": "/api/supply-prices",
    "shops": "/api/shops",
}


def _get(base, path):
    try:
        r = httpx.get(base.rstrip("/") + path, timeout=15.0)
    except Exception as e:
        return None, ("%s: %s: %s" % (path, type(e).__name__, e))[:300]
    if r.status_code != 200:
        return None, ("%s: HTTP %s: %s" % (path, r.status_code, (r.text or "")[:200]))
    try:
        return r.json(), None
    except Exception as e:
        return None, "%s: bad JSON (%s)" % (path, type(e).__name__)


def _list(x, *keys):
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        for k in keys:
            v = x.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                return [dict(val, _key=key) if isinstance(val, dict) else {"_key": key, "_val": val} for key, val in v.items()]
        for v in x.values():
            if isinstance(v, list):
                return v
    return []


def _first(d, *keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _num(v):
    try:
        return float(v)
    except Exception:
        return None


def _restock(d):
    if not isinstance(d, dict):
        return {}
    nxt = _first(d, "next", "next_window", "window")
    nxt = nxt if isinstance(nxt, dict) else {}
    return {
        "now": _first(d, "now", "server_now", "time"),
        "next_open": _first(d, "next_open", "opens_at", "next_opens_at") or _first(nxt, "opens_at", "open", "start"),
        "closes_at": _first(d, "closes_at") or _first(nxt, "closes_at", "close", "end"),
        "open": _first(d, "open", "is_open"),
    }


def _village(d):
    if not isinstance(d, dict):
        return {}
    src = d.get("village") if isinstance(d.get("village"), dict) else d
    return {k: src.get(k) for k in ("day", "part", "weather", "market_day", "payday")}


def _top_sold(d):
    agg = {}
    for e in _list(d, "entries", "ledger", "items", "events"):
        if not isinstance(e, dict):
            continue
        if (e.get("kind") or e.get("type")) != "settle":
            continue
        item = _first(e, "item", "item_name", "name", "sku")
        if isinstance(item, dict):
            item = _first(item, "name", "sku", "id")
        if item is None:
            continue
        item = str(item)
        amt = _num(_first(e, "amount", "price", "credits"))
        shop = _first(e, "shop", "shop_name", "seller", "to")
        a = agg.setdefault(item, {"item": item, "count": 0, "total": 0.0, "priced": 0, "shops": set()})
        a["count"] += 1
        if amt is not None:
            a["total"] += amt
            a["priced"] += 1
        if shop is not None:
            a["shops"].add(str(shop))
    out = []
    for a in sorted(agg.values(), key=lambda a: (-a["count"], a["item"]))[:15]:
        out.append({
            "item": a["item"],
            "count": a["count"],
            "total": round(a["total"]),
            "avg_price": round(a["total"] / a["priced"]) if a["priced"] else None,
            "shops": sorted(a["shops"]),
        })
    return out


def _surge(d):
    if isinstance(d, dict) and isinstance(d.get("surge"), list):
        return sorted(str(s.get("sku") if isinstance(s, dict) else s) for s in d["surge"])
    out = set()
    for e in _list(d, "prices", "skus", "items", "supply"):
        if not isinstance(e, dict):
            continue
        sku = _first(e, "sku", "_key", "id", "name")
        flag = _first(e, "surge", "surging", "is_surge")
        status = str(_first(e, "status", "tag", "state") or "").lower()
        if sku is not None and (flag is True or (isinstance(flag, (int, float)) and not isinstance(flag, bool) and flag > 1) or "surge" in status):
            out.add(str(sku))
    return sorted(out)


def _shop_skus(shop):
    skus = set()
    st = _first(shop, "stock_by_sku", "stock", "inventory", "skus")
    if isinstance(st, dict):
        for sku, q in st.items():
            n = _num(q.get("qty", q.get("count", 1)) if isinstance(q, dict) else (len(q) if isinstance(q, list) else q))
            if n is None or n > 0:
                skus.add(str(sku))
    elif isinstance(st, list):
        for u in st:
            if isinstance(u, dict):
                sku = _first(u, "sku", "item", "name")
                n = _num(_first(u, "qty", "count", "quantity"))
                if sku is not None and (n is None or n > 0):
                    skus.add(str(sku))
            elif isinstance(u, str):
                skus.add(u)
    return skus


def _crowded(d):
    shops = _list(d, "shops", "items")
    counts = {}
    for s in shops:
        if not isinstance(s, dict):
            continue
        for sku in _shop_skus(s):
            counts[sku] = counts.get(sku, 0) + 1
    return sorted(k for k, v in counts.items() if v >= 3), len(shops)


def run(args, kit):
    base = getattr(kit, "market", "") or "https://market.ourolabs.ai"
    errors = []
    data = {}
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {k: ex.submit(_get, base, p) for k, p in PATHS.items()}
        for k, f in futs.items():
            try:
                d, err = f.result(timeout=25)
            except Exception as e:
                d, err = None, "%s: %s" % (PATHS[k], type(e).__name__)
            data[k] = d
            if err:
                errors.append(err)
    result = {"restock": {}, "village": {}, "top_sold": [], "surge": [], "skus_stocked_by_3plus_shops": [], "shop_count": 0, "errors": errors}
    steps = [
        ("restock", lambda: result.__setitem__("restock", _restock(data["restock"]))),
        ("village", lambda: result.__setitem__("village", _village(data["village"]))),
        ("ledger", lambda: result.__setitem__("top_sold", _top_sold(data["ledger"]))),
        ("supply", lambda: result.__setitem__("surge", _surge(data["supply"]))),
    ]
    for name, fn in steps:
        if data.get(name) is None:
            continue
        try:
            fn()
        except Exception as e:
            errors.append("parse %s: %s: %s" % (name, type(e).__name__, e))
    if data.get("shops") is not None:
        try:
            crowded, n = _crowded(data["shops"])
            result["skus_stocked_by_3plus_shops"] = crowded
            result["shop_count"] = n
        except Exception as e:
            errors.append("parse shops: %s: %s" % (type(e).__name__, e))
    result["ok"] = not errors
    return result
