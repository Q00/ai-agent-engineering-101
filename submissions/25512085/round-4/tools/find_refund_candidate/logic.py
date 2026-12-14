"""Private settlement projections; commitment checks use the published market format."""
import hashlib
import hmac
import json
from pathlib import Path
import re

MARKET = "https://market.ourolabs.ai"
CACHE = Path("data") / "sealed-cache"
HEX64 = re.compile(r"[a-f0-9]{64}")
TX = re.compile(r"0x[a-fA-F0-9]{64}")
ID = re.compile(r"[A-Za-z0-9_.:@-]{1,128}")
SKU = re.compile(r"G[a-fA-F0-9]{8}", re.I)


def buyer_alias(buyer):
    if not isinstance(buyer, str) or not buyer or len(buyer) > 160:
        return None
    return "sealed:" + hashlib.sha256(("aquarium-settlement-buyer-v1\0" + buyer).encode()).hexdigest()[:24]


def is_sealed(row):
    data = row.get("data") if isinstance(row, dict) else None
    return (isinstance(data, dict) and row.get("kind") == "settle"
            and type(row.get("seq")) is int and row["seq"] > 0
            and isinstance(data.get("sealed"), str) and HEX64.fullmatch(data["sealed"]))


def verify_sealed(public, response):
    if not is_sealed(public) or not isinstance(response, list) or len(response) != 1:
        return None
    reveal = response[0]
    if not isinstance(reveal, dict):
        return None
    ref = public["data"]
    data, salt = reveal.get("data"), reveal.get("salt")
    if (reveal.get("seq") != public["seq"] or reveal.get("kind") != "settle"
            or not isinstance(data, dict) or not isinstance(salt, str)
            or not re.fullmatch("[a-f0-9]{32}", salt) or reveal.get("sealed") != ref["sealed"]
            or not isinstance(ref.get("shop"), str) or not ref["shop"]
            or not isinstance(ref.get("order"), str) or not ref["order"]
            or data.get("shop") != ref["shop"] or data.get("order") != ref["order"]):
        return None
    try:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        return None
    if not hmac.compare_digest(hashlib.sha256(salt.encode("ascii") + raw).hexdigest(), ref["sealed"]):
        return None
    return data


def project_sealed(public, data):
    price, fee = data.get("amount"), data.get("shop_fee")
    if fee is None and not data.get("tx_hash") and data.get("market_fee") is None:
        fee = 0  # documented off-chain settlement; not a guessed on-chain fee
    obj = {"seq": public["seq"], "order": data.get("order"), "shop": data.get("shop"),
           "sku": data.get("sku"), "unit": data.get("unit"), "price": price, "shop_fee": fee,
           "buyer": buyer_alias(data.get("buyer")), "grade": data.get("grade"),
           "sealed": public["data"]["sealed"], "schema": 1}
    return obj if valid_projection(public, obj) else None


def valid_projection(public, obj):
    if not is_sealed(public) or not isinstance(obj, dict):
        return False
    ref = public["data"]
    return (
        set(obj) == {"seq", "order", "shop", "sku", "unit", "price", "shop_fee", "buyer", "grade", "sealed", "schema"}
        and obj["schema"] == 1 and obj["seq"] == public["seq"]
        and obj["order"] == ref.get("order") and isinstance(obj["order"], str) and bool(ID.fullmatch(obj["order"]))
        and obj["shop"] == ref.get("shop") and isinstance(obj["shop"], str)
        and obj["sealed"] == ref["sealed"]
        and isinstance(obj["sku"], str) and bool(SKU.fullmatch(obj["sku"]))
        and isinstance(obj["unit"], str) and bool(ID.fullmatch(obj["unit"]))
        and type(obj["price"]) is int and 0 < obj["price"] <= 10**10
        and type(obj["shop_fee"]) is int and 0 <= obj["shop_fee"] <= obj["price"]
        and isinstance(obj["buyer"], str) and bool(re.fullmatch(r"sealed:[a-f0-9]{24}", obj["buyer"]))
        and obj["grade"] in ("A", "B", "C", None)
    )


def lookup(project, row):
    if not is_sealed(row):
        return None
    path = project / CACHE / f"{row['seq']}.json"
    try:
        with path.open("rb") as f:
            raw = f.read(4097)
        doc = json.loads(raw) if len(raw) <= 4096 else None
        return doc if valid_projection(row, doc) else None
    except (ValueError, OSError, RecursionError):
        return None


def ledger_rows(doc):
    if isinstance(doc, dict):
        doc = doc.get("entries", doc.get("events", doc.get("ledger")))
    return [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []


def own_settlements(project, doc, shop_url):
    for row in ledger_rows(doc):
        data = row.get("data")
        if row.get("kind") != "settle" or not isinstance(data, dict):
            continue
        if data.get("sealed"):
            cached = lookup(project, row)
            if cached:
                yield {**row, "data": {**data, **cached}, "basis": "actual"}
            elif data.get("shop") == shop_url:
                yield {**row, "basis": "unresolved_sealed"}
        elif shop_url and data.get("shop") == shop_url:
            yield {**row, "basis": "actual"}


def fetch_verified(row, get):
    """Caller provides a bounded GET transport with an injected shop identity."""
    if not is_sealed(row):
        return None
    return verify_sealed(row, get("/api/ledger/sealed", {"seq": row["seq"]}))


import httpx


def run(args, kit):
    raw = str(args.get("query", "")).strip()[:160]
    if kit.testing:
        return {"ok": True, "matches": [], "count": 0}
    after = max(-500, int(args.get("after", -500)))
    r = httpx.get(kit.market.rstrip("/") + "/api/ledger", params={"after": after}, timeout=15)
    r.raise_for_status()
    matches = []
    for row in own_settlements(Path.cwd(), r.json(), (kit.shop_url or "").rstrip("/")):
        d = row["data"]
        fields = [str(row.get("seq", "")), *(str(d.get(k, "")) for k in ("order", "buyer", "name", "sku", "unit", "item"))]
        if not raw or any(raw.casefold() in f.casefold() for f in fields) or buyer_alias(raw) == d.get("buyer"):
            matches.append(row)
    return {"ok": True, "matches": matches[-100:], "count": len(matches)}
