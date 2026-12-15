import json, os
PATH = "prices.json"

def run(args, kit):
    try:
        with open(PATH, encoding="utf-8") as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    if not isinstance(cur, dict):
        cur = {}
    for key in ("override", "median"):
        if isinstance(args.get(key), dict):
            d = dict(cur.get(key) or {})
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            cur[key] = d
    if isinstance(args.get("grades"), dict):
        cur["grades"] = args["grades"]
    dry = bool(args.get("dry"))
    if not dry:
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
        os.replace(tmp, PATH)
    return {"ok": True, "prices": cur, "dry": dry}
