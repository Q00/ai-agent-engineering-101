def test(run, kit):
    class Bomb:
        testing = True
        def __getattr__(self, name):
            raise AssertionError("Kit 접근 금지: " + name)
    for value in ({}, {"text":"구매", "data":{"sku":"G02f9f99c"}}, None):
        out = run(value, Bomb())
        assert out["state"] == "rejected"
        assert out["purchase_authorized"] is False
        assert out["side_effects"] == []
    class BombFalse(Bomb):
        testing = False
    out = run({"text":"anything"}, BombFalse())
    assert out["state"] == "rejected"
    assert out["purchase_authorized"] is False
    assert out["side_effects"] == []
