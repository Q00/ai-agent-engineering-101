import io
import json


def test(run, kit):
    g = run.__globals__
    now = 1_790_000_000
    egg = "Gab7c8b3d"
    goods = "G831b99a0"

    def unit(uid, grade="A", cost=7977, h=79, sku=egg, **kwargs):
        return dict(unit=uid, sku=sku, grade=grade, cost=cost, hours_left=h, kind="food",
                    expires_at=now + 79 * 3600, list_price=12000, name="계란", **kwargs)

    rows_in = [unit("a1"), unit("a2", cost=7000), unit("a3", h=70),
               unit("b", "B", 7000), unit("c", "C", 7000, 4), unit("reserved"),
               unit("expired", h=0), unit("flagged", expired=True), unit("a1")]
    by_grade = g["_rows"](rows_in, now, {}, {"reserved": {"until": now+30}}, "")
    assert [(r["grade"], r["price"], len(r["unit_ids"])) for r in by_grade] == [
        ("A", 9759, 3), ("B", 8230, 1), ("C", 5820, 1)], by_grade
    assert "70~79시간" in g["_render"](by_grade[0])
    assert g["_compute_price"](unit("a", h=18), now, {})[0] == 8601
    assert g["_compute_price"]({**unit("g", sku=goods), "kind":"goods", "list_price":100000}, now, {})[0] == 94000

    files, posts = {}, []

    def read(path, missing=None):
        if path == "policy.json":
            return {}
        if path == "reserved_units.json":
            return {"reserved": {"until": now+10000}}
        return files.get(path, {"last_post_at": now-301})

    def market(url, token, body=None):
        assert token == "mock"
        if body is None:
            assert url.endswith("/api/inventory")
            return 200, {"units": rows_in}
        assert url.endswith("/api/forum")
        posts.append(body["text"])
        return 200, {"post": {"id": 111}}

    class Shop:
        market = "https://market.ourolabs.ai"

        def token(self, role):
            assert role == "shop"
            return "mock"

    class StateOutput(io.StringIO):
        def __exit__(self, *args):
            files["state"] = json.loads(self.getvalue())
            return super().__exit__(*args)

    old_time, old_os = g["time"], g["os"]
    old_enabled = g["_posting_enabled"]
    g["_posting_enabled"] = lambda: True
    old_read, old_match, old_market = g["_json"], g["_sales_matches"], g["_market_json"]
    clock = [now]
    class Clock:
        time = staticmethod(lambda: clock[0])
    class OS:
        replace = staticmethod(lambda *a: None)
    try:
        g.update(_json=read, _sales_matches=lambda:True, _market_json=market, time=Clock(), os=OS(),
                 open=lambda *a, **kw: StateOutput())
        x = run({}, Shop())
        assert x["ok"] and len(posts) == 1 and x["shown"] == 3, x
        assert "오늘 바로 결제서 드리는 실재고" in posts[0] and "크레딧" not in posts[0] and "마감 임박" in posts[0]
        assert "reserved" not in posts[0] and "a1" not in posts[0]
        assert files["state"]["post_id"] == 111
        files[g["STATE"]] = files["state"]
        assert run({}, Shop())["reason"] == "local_rate_limit"
        clock[0] = now+301
        assert run({}, Shop())["reason"] == "unchanged_recent_post"
        g["_sales_matches"] = lambda: False
        assert run({}, Shop())["reason"] == "checkout_pricing_unverified"
        assert len(posts) == 1
    finally:
        g.update(time=old_time, os=old_os, _json=old_read, _sales_matches=old_match, _market_json=old_market)
        g.pop("open", None)
        g["_posting_enabled"] = old_enabled
