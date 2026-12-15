def test(run, kit):
    assert run({}, kit)["error"] == "sku_required"
    for op in ("get", "register", "post"):
        result = run({"op": op, "sku": "G123", "price": 5415}, kit)
        assert not result["ok"] and result["next_tool"] == "sell_campaign"
        assert result["args"] == {"mode": "competitive", "sku": "G123", "activate": False}
