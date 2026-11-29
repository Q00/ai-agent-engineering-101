import json

import httpx


FIELDS = ("unit", "sku", "name", "grade", "cost", "expires_at")
PAGE_SIZE = 5
OBSERVATION_BUDGET = 1900


def summarize_inventory(data, args):
    units = data.get("units") if isinstance(data, dict) else None
    if not isinstance(units, list):
        return {"error": "market response has no inventory list"}

    page = args.get("page", 1)
    if type(page) is not int or page < 1:
        return {"error": "page must be a positive integer"}
    filters = {key: args[key] for key in ("unit", "sku") if key in args}
    if any(not isinstance(value, str) or not value for value in filters.values()):
        return {"error": "unit and sku must be nonempty strings"}

    matches = [
        {key: row.get(key) for key in FIELDS}
        for row in units
        if all(row.get(key) == value for key, value in filters.items())
    ]
    matches.sort(key=lambda row: (
        row["expires_at"] is None,
        row["expires_at"] or 0,
        row["unit"] or "",
    ))
    for row in matches:
        name = row["name"]
        if isinstance(name, str) and len(name) > 96:
            row["name"] = name[:95] + "…"

    start = (page - 1) * PAGE_SIZE
    stop = start + PAGE_SIZE
    result = {
        "matched": len(matches),
        "next_page": page + 1 if stop < len(matches) else None,
        "units": matches[start:stop],
    }
    observation = json.dumps({"ok": True, "result": result}, ensure_ascii=False)
    if len(observation) > OBSERVATION_BUDGET:
        return {"error": "inventory fields exceed response budget; query by exact unit"}
    return result


def run(args, kit):
    response = httpx.get(
        kit.market + "/api/inventory",
        headers={"Authorization": "Bearer " + kit.token("shop")},
        timeout=20,
    )
    if response.status_code != 200:
        return {"error": "market inventory unavailable", "status": response.status_code}
    return summarize_inventory(response.json(), args)
