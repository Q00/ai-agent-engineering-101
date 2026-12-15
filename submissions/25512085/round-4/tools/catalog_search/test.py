def test(run, kit):
    import types
    import sys

    rows = [
        {"sku": "G1", "name": "돼지고기 500g", "kind": "food"},
        {"sku": "G2", "name": "삼겹살 500 g", "kind": "food"},
        {"sku": "G3", "name": "삼겹살 1500g", "kind": "food"},
        {"sku": "G4", "name": "볶음아몬드", "category": "식품>견과류", "kind": "food"},
        {"sku": "G5", "name": "배추김치", "category": "식품>김치/반찬/즉석요리>김치", "kind": "food"},
        {"sku": "G6", "name": "뼈없는 갈비탕", "kind": "food"},
    ]
    stock = {"G2": 2, "G4": 3, "G5": 1, "G6": 1}
    calls = []
    chosen = types.SimpleNamespace(market=kit.market, name="Fixture", token=kit.token)
    class Resp:
        def __init__(self, value):
            self.value = value
        def raise_for_status(self):
            pass
        def json(self):
            return self.value
    def get(url, **kwargs):
        calls.append(url.rsplit("/", 1)[-1])
        return Resp({"shops": [{"name": "Fixture", "stock": stock}]} if url.endswith("/shops") else rows)
    old = sys.modules.get("httpx")
    sys.modules["httpx"] = types.SimpleNamespace(get=get, HTTPError=ValueError)
    try:
        out = run({"query": "돼지고기 500g"}, chosen)
        assert next(iter(out)) == "guidance"
        assert out["stock_match_count"] == 1
        assert all("list_price" not in row for row in out["matches"])
        assert [(x["sku"], x["our_stock_count"], x["in_our_stock"]) for x in out["matches"]] == [
            ("G2", 2, True), ("G1", 0, False)]
        assert calls == ["shops", "catalog"]
        assert [r["sku"] for r in run({"query": "견과류"}, chosen)["matches"]] == ["G4"]
        assert [r["sku"] for r in run({"query": "즉석식품"}, chosen)["matches"]] == ["G6"]
        calls.clear()
        legacy = run({"query": "돼지고기 500g", "scope": "catalog"}, chosen)
        assert set(legacy) == {"ok", "query", "matches", "count"} and calls == ["catalog"]
        assert legacy["count"] == 1 and legacy["matches"][0]["sku"] == "G1"
        assert "our_stock_count" not in legacy["matches"][0]
        chosen.name = "Missing"
        assert run({"query": "돼지고기"}, chosen)["error"] == "stock_unavailable"
        assert run({"query": "돼지고기", "scope": "bad"}, chosen)["error"] == "invalid_scope"
    finally:
        if old is None:
            sys.modules.pop("httpx", None)
        else:
            sys.modules["httpx"] = old
