import json

def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _merge(d, key, changes):
    cur = d.get(key)
    if not isinstance(cur, dict):
        cur = {}
    for k, v in (changes or {}).items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = int(v)
    d[key] = cur

def run(args, kit):
    path = "prices.json"
    d = _load(path)
    _merge(d, "override", args.get("override"))
    _merge(d, "median", args.get("median"))
    if isinstance(args.get("grades"), dict):
        g = d.get("grades") if isinstance(d.get("grades"), dict) else {}
        g.update(args["grades"])
        d["grades"] = g
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return {"ok": True, "prices": d}
