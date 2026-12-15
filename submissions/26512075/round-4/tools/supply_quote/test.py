def test(run, kit):
    from contextlib import closing
    import json
    import sqlite3
    from types import SimpleNamespace
    from unittest.mock import patch
    import uuid
    import httpx

    sku = "G2d703bf8"
    fixture = SimpleNamespace(market="https://market.example", name="test-shop", token=lambda role: "synthetic")
    args = {"mode": "quote", "user": "guest-test", "sku": sku, "qty": 1}
    calls = []
    responses = [(429, {"opens_at": 1050}), (503, {}), (429, {"opens_at": 1150}),
                 (402, {"total": 12345, "units": [{"sku": sku}]})]

    def serve(req):
        if req.method == "GET":
            assert req.url.path == "/api/catalog"
            return httpx.Response(200, json=[{"sku": sku, "name": "표백제"}])
        assert req.method == "POST" and req.url.path == "/api/supply"
        assert json.loads(req.content) == {"sku": sku, "qty": 1}
        calls.append(req.url.path)
        code, body = responses.pop(0)
        return httpx.Response(code, json=body)

    uri = "file:" + uuid.uuid4().hex + "?mode=memory&cache=shared"
    factory = httpx.Client
    with (closing(sqlite3.connect(uri, uri=True)) as anchor, patch.dict(run.__globals__, {"DB": uri}),
          patch("httpx.Client", side_effect=lambda **kw: factory(transport=httpx.MockTransport(serve), **kw)),
          patch("time.time", return_value=1000) as clock):
        try:
            run({"sku": sku, "qty": 21}, fixture)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid quantity accepted")
        assert "error" in run({**args, "sku": "Gffffffff"}, fixture) and not calls
        first = run(args, fixture)
        assert "다음 개장" in first["reply"] and run(args, fixture)["queued"] == first["queued"]
        assert run({"mode": "poll"}, fixture)["wait"] == 50 and len(calls) == 1
        clock.return_value = 1051
        run({"mode": "poll"}, fixture)
        assert run({"mode": "poll"}, fixture)["wait"] == 30
        clock.return_value = 1082
        run({"mode": "poll"}, fixture)
        assert len(calls) == 3
        clock.return_value = 1151
        run({"mode": "poll"}, fixture)
        notice = run({"mode": "poll"}, fixture)["notice"]
        assert notice["user"] == "guest-test"
        assert notice["id"] == first["queued"] and "12,345 credits" in notice["message"]
        assert notice["message"].splitlines()[-1] == f"입고 예약 {sku} 1개 총액상한 12345"
        assert run({"mode": "poll"}, fixture)["notice"] == notice  # restart before chat acknowledgement
        assert run({"mode": "ack", "id": notice["id"]}, fixture)["ack"]
        assert run({"mode": "poll"}, fixture)["wait"] == 60 and len(calls) == 4
        responses.append((402, {"total": 150, "units": [{"sku": sku}]}))
        immediate = run({"sku": sku, "qty": 1}, fixture)
        assert immediate["status"] == 402 and immediate["quote"]["total"] == 150
        for qty, total in ((1, 50001), (4, 2000)):
            quote = {"total": total, "units": [{"sku": sku}] * qty}
            reply = run.__globals__["format_result"]("표백제", sku, qty, 402, quote)
            assert "입고 예약" not in reply
    return "immediate quote, duplicate enqueue, reconnect, moved opening, persistent notice and acknowledgement verified"
