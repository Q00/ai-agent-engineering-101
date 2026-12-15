def test(run, kit):
    out = run({"limit": 3, "category_contains": "침구"}, kit)
    assert isinstance(out, dict) and isinstance(out.get("rows"), list)
    assert out["count"] >= 1
    for row in out["rows"]:
        assert "\ufffd" not in (row.get("name") or "")
