import json
import types

KEYS = ("restock", "village", "top_sold", "surge", "skus_stocked_by_3plus_shops", "errors")

FAKE = {
    "/api/restock": {"now": 1795516146, "next": {"opens_at": 1795517000, "closes_at": 1795518000}},
    "/api/village": {"day": 3, "part": "evening", "weather": "rain", "market_day": False, "payday": True},
    "/api/ledger?after=-300": {"entries": [
        {"kind": "settle", "item": "\uc6b0\uc720", "amount": 1200, "shop": "A"},
        {"kind": "settle", "item": "\uc6b0\uc720", "amount": 1400, "shop": "B"},
        {"kind": "settle", "item": "\ub77c\uba74", "amount": 900, "shop": "A"},
        {"kind": "order", "item": "\ub77c\uba74", "amount": 5}
    ]},
    "/api/supply-prices": {"prices": [{"sku": "milk", "surge": True}, {"sku": "ramen", "surge": False}]},
    "/api/shops": {"shops": [
        {"name": "A", "stock_by_sku": {"milk": 2, "ramen": 1}},
        {"name": "B", "stock_by_sku": {"milk": 1, "ramen": 0}},
        {"name": "C", "stock_by_sku": {"milk": 3}}
    ]},
}


class _Resp:
    def __init__(self, code, body):
        self.status_code = code
        self._body = body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def _fake_get(url, timeout=None, **kw):
    for path, body in FAKE.items():
        if url.endswith(path):
            return _Resp(200, body)
    return _Resp(404, {"error": "nf"})


def _fail_get(url, timeout=None, **kw):
    raise ConnectionError("unreachable")


def test(run, kit):
    g = run.__globals__
    orig = g["httpx"]
    try:
        g["httpx"] = types.SimpleNamespace(get=_fake_get)
        r = run({}, kit)
        json.dumps(r)
        for k in KEYS:
            assert k in r, k
        assert isinstance(r["errors"], list) and r["errors"] == [], r["errors"]
        assert r["restock"]["now"] == 1795516146
        assert r["restock"]["next_open"] == 1795517000
        assert r["village"]["payday"] is True
        top = r["top_sold"][0]
        assert top["item"] == "\uc6b0\uc720" and top["count"] == 2 and top["avg_price"] == 1300
        assert top["shops"] == ["A", "B"]
        assert len(r["top_sold"]) == 2
        assert r["surge"] == ["milk"]
        assert r["skus_stocked_by_3plus_shops"] == ["milk"]

        g["httpx"] = types.SimpleNamespace(get=_fail_get)
        r = run({}, kit)
        json.dumps(r)
        for k in KEYS:
            assert k in r, k
        assert isinstance(r["errors"], list) and len(r["errors"]) == 5
        assert r["ok"] is False and r["top_sold"] == []
    finally:
        g["httpx"] = orig
