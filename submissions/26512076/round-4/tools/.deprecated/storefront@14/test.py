def test(run, kit):
    holder = {"sku": "G0026722f", "unit": "u-holder", "grade": "B"}
    tea = {"sku": "G0746760c", "unit": "u-tea", "grade": "A"}
    tea["cert"] = {"cert": dict(tea), "sig": "mock"}
    in_stock = {"units": [holder, tea]}
    req = {"text": "둥굴레차 하나 사고 싶어요"}
    quote = run({"text": "뭐 파세요?", "mock_inventory": {"units": [holder]}}, kit)
    assert "G0026722f" in quote["reply"] and "G0746760c" not in quote["reply"]
    assert run({**req, "mock_inventory": {"units": [holder]}}, kit)["state"] == "input_required"
    assert run({**req, "mock_inventory": {"units": [{**tea, "expires_at": 1}]}}, kit)["state"] == "input_required"
    got = run({**req, "mock_inventory": in_stock}, kit)
    assert got["state"] == "completed" and "2,750" in got["reply"] and got["data"]["checkout_jwt"]
    old = run({"data": {"sku": "G0026722f"}, "mock_inventory": in_stock}, kit)
    assert old["state"] == "completed" and "3,200" in old["reply"]
