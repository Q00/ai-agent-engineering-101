def test(run, kit):
    build = run.__globals__["build"]
    rows = [{"sku": "G12345678", "group": "가구", "name": "책상"}]
    assert "현재: 책상, A등급" in build(rows, {"G12345678": {"A"}})["description"]
    card = build(rows, {})
    assert "가전·가구(현재:" not in card["description"] and len(card["skills"]) == 7
    return {"passed": True}
