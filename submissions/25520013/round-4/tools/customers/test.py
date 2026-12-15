def test(run, kit):
    from unittest.mock import patch

    call = run.__globals__["_call"]
    name = run.__globals__["TOOL_NAME"]
    if name == "note":
        result = run({"text": ""}, kit)
        assert result.startswith("FAIL:")
    elif name == "buy":
        assert run({"items": [{"sku": "X", "qty": True}]}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"open": False}}):
            result = run({"items": [{"sku": "X", "qty": 1}]}, kit)
        assert result.startswith("FAIL: 공급 창 닫힘")
    elif name == "price":
        assert run({"sku": "X", "grade": "A", "credits": -1}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"units": 2, "min": 1400, "max": 1500}}):
            result = run({"sku": "X", "grade": "A", "credits": 1000}, kit)
        assert result.startswith("OK") and "1,400~1,500크레딧" in result
    elif name == "customers":
        wrong = "G13e9e4ca"
        trial = '시세 없는 품절 후보 전기주전자 · buy {"items":[{"sku":"X","qty":1}]}'
        with patch.dict(run.__globals__, {"_call": lambda *args: {"asks": {wrong: 4}, "miss": {wrong: {"6h": 4}}},
                                        "verified_stockouts": lambda: ({"X": 2}, trial)}):
            result = run({"mode": "demand", "sku": "X"}, kit)
            unverified = run({"mode": "demand", "sku": wrong}, kit)
            for args in ({}, {"mode": "demand"}):
                summary = run(args, kit)
                assert summary.startswith("OK") and "품절 문의 X 2건" in summary
                assert summary.splitlines()[1] == trial and wrong not in summary
        assert result.startswith("OK") and "X" in result and "2건" in result
        assert "품절 문의 0건" in unverified
    else:
        with patch.dict(run.__globals__, {"_call": lambda *args: {"status": 503}}):
            result = run({"mode": "post"}, kit)
        assert result.startswith("FAIL: HTTP 503")
    assert run.__globals__["_call"] is call and len(result) <= 800
    return "input and result contract"
