import json
import httpx


def _decode(raw):
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def run(args, kit):
    limit = max(1, min(int(args.get("limit", 20)), 200))
    sub = args.get("category_contains") or ""
    r = httpx.get(kit.market.rstrip("/") + "/api/catalog", timeout=20)
    r.raise_for_status()
    data = json.loads(_decode(r.content))
    rows = data.get("rows", []) if isinstance(data, dict) else data
    if sub:
        rows = [x for x in rows if sub in (x.get("category") or "")]
    rows = sorted(rows, key=lambda x: x.get("list_price") or 0)
    return {"count": len(rows), "rows": rows[:limit]}
