def test(run,kit):
    from types import SimpleNamespace
    from unittest.mock import patch
    import httpx
    kit = SimpleNamespace(market="https://market.example")
    try:
        run({"path":"//evil"}, kit)
        raise AssertionError("invalid path accepted")
    except ValueError:
        pass
    sku = "Gabcdef12"
    def read(req):
        assert req.method == "GET" and "authorization" not in req.headers
        if req.url.path == "/api/catalog":
            return httpx.Response(200,json={"items":[{"sku":sku,"name":"유한젠 살균 표백제 과탄산소다 2Kg"},
                {"sku":"G01234567","name":"유한젠 산소계 표백제 12kg"}]})
        assert req.url.path == "/api/forum"
        if "since" in req.url.params:
            assert req.url.params["since"] == "49"
        return httpx.Response(200,json=[{"id":50,"author":"fixture","text":sku + " 홍보"}])
    factory = httpx.Client
    with patch("httpx.Client",side_effect=lambda **kw: factory(transport=httpx.MockTransport(read),**kw)):
        def find(query): return run({"mode":"catalog","query":query},kit)
        assert find("유한젠 산소계 표백제 2 kg")["candidates"] == [{"sku":sku,"name":"유한젠 살균 표백제 과탄산소다 2Kg"}]
        assert find("유한젠")["status"] == "ambiguous" and find("주방세제")["status"] == "not_found"
        assert run({"mode":"forum","post_id":"50"},kit)["posts"][0]["id"] == 50
        assert run({"mode":"forum","sku":"G11111111"},kit)["matches"] == 0
    return "catalog name and size, ambiguity, missing product, GET-only forum ID and SKU search verified"
