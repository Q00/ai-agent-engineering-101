def test(run, kit):
    import sqlite3
    import uuid
    from contextlib import closing
    from types import SimpleNamespace
    from unittest.mock import patch
    import httpx

    fixture = SimpleNamespace(name="fixture-shop", market="https://market.example",
                              address=lambda _: "wallet", token=lambda _: "test")
    sku = "G01020304"
    args = {"text": sku + " 표백제 A등급 1개", "sku": sku, "qty": 1, "grade": "A", "request_id": "a"*32}
    rows = [{"id": 12, "author": "fixture-shop", "role": "shop", "text": "예전 홍보 " + sku}]
    writes = []
    lost = False
    units = [{"sku": sku, "grade": "A", "expires_at": None}]
    def send(req):
        if req.method == "GET" and req.url.path == "/api/forum":
            return httpx.Response(200, json=rows if "since" in req.url.params else [])
        if req.method == "GET" and req.url.path == "/api/inventory":
            assert req.headers["Authorization"] == "Bearer test"
            return httpx.Response(200, json={"units": units})
        assert req.method == "POST" and req.url.path == "/api/forum"
        writes.append(req)
        if lost:
            raise httpx.ReadTimeout("response lost")
        return httpx.Response(200, json={"post": 99 + len(writes)})
    uri = "file:" + uuid.uuid4().hex + "?mode=memory&cache=shared"
    factory = httpx.Client
    with (closing(sqlite3.connect(uri, uri=True)), patch.dict(run.__globals__, DB=uri),
          patch("httpx.Client", side_effect=lambda **kw: factory(transport=httpx.MockTransport(send), **kw))):
        first = dict(args, post_id="12")
        assert run(first, fixture) == {"state": "duplicate", "post": 12}
        assert run(dict(first, mode="publish"), fixture)["state"] == "duplicate"
        assert run(dict(first, mode="decline"), fixture)["state"] == "declined"
        assert run(dict(first, mode="publish", approved_previous=12), fixture)["state"] == "declined"
        assert not writes
        second = dict(first, mode="publish", request_id="b"*32, approved_previous=12)
        units.clear()
        assert run(second, fixture)["state"] == "insufficient_stock"
        assert not writes
        units.append({"sku": sku, "grade": "A"})
        assert run(second, fixture)["post"] == 100
        assert run(second, fixture) == {"state": "posted", "post": 100}
        assert len(writes) == 1
        third = dict(second, request_id="c"*32)
        assert run(third, fixture) == {"state": "duplicate", "post": 100}
        lost = True
        assert run(dict(third, approved_previous=100), fixture)["state"] == "uncertain"
        assert run(dict(third, request_id="d"*32, approved_previous=100), fixture)["state"] == "uncertain"
        assert len(writes) == 2
    return "prior public receipt, decline, approve, stock check, replay and uncertain outcome verified"
