import json



def test(run, kit):
    summarize_inventory = run.__globals__["summarize_inventory"]
    rows = [
        {
            "unit": f"u-{index:012x}",
            "sku": f"G{index % 3:08x}",
            "name": "긴 한글 상품명 " * 40,
            "grade": "B",
            "cost": 10000,
            "expires_at": 1796142912 - index if index else None,
            "cert": "large certificate " * 200,
        }
        for index in range(37)
    ]
    inventory = {"units": rows}
    page = 1
    seen = []
    while page is not None:
        result = summarize_inventory(inventory, {"page": page})
        assert result["matched"] == 37
        assert len(json.dumps({"ok": True, "result": result}, ensure_ascii=False)) <= 1900
        assert len(result["units"]) <= 5
        assert all("cert" not in item for item in result["units"])
        seen.extend(item["unit"] for item in result["units"])
        page = result["next_page"]
    assert seen == [row["unit"] for row in rows[:0:-1]] + [rows[0]["unit"]]
    result = summarize_inventory(inventory, {"unit": rows[-1]["unit"]})
    assert result["matched"] == 1
    assert result["units"][0]["cost"] == 10000
    assert summarize_inventory(inventory, {"sku": "G00000000"})["matched"] == 13
    assert summarize_inventory(inventory, {"unit": "u-ffffffffffff"})["units"] == []
    assert "error" in summarize_inventory({}, {})
    assert "error" in summarize_inventory(inventory, {"page": "2"})
    assert summarize_inventory(inventory, {"page": 9})["next_page"] is None
    rows[0]["unit"] = "x" * 7000
    assert "error" in summarize_inventory(inventory, {"unit": rows[0]["unit"]})

    assert run({"unit": "햅쌀 씻어나온쌀 5kg", "sku": "씻어나온쌀"}, None)["field"] == "unit"
    assert run({"sku": "새우 낙지 볶음밥"}, None)["field"] == "sku"
