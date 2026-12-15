def test(run, kit):
    now = 1000000
    fx = {
        "now": now,
        "entries": [
            {"type": "settle", "ts": now - 100, "data": {"sku": "A", "amount": 10000}},
            {"type": "settle", "ts": now - 200, "data": {"sku": "A", "amount": 12000}},
            {"type": "settle", "ts": now - 300, "data": {"sku": "A", "amount": 11000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "B", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "C", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "C", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "D", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "D", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "G", "amount": 9000}},
            {"type": "settle", "ts": now - 100, "data": {"sku": "G", "amount": 9000}},
            {"type": "settle", "ts": now - 9 * 3600, "data": {"sku": "A", "amount": 1}},
            {"type": "supply", "ts": now - 1000, "data": {"sku": "A", "total": 5000, "qty": 1}},
            {"type": "supply", "ts": now - 1000, "data": {"sku": "B", "total": 1000, "qty": 1}},
            {"type": "supply", "ts": now - 1000, "data": {"sku": "C", "total": 20000, "qty": 1}},
            {"type": "supply", "ts": now - 1000, "data": {"sku": "D", "total": 1000, "qty": 1}},
            {"type": "supply", "ts": now - 1000, "data": {"sku": "G", "total": 1000, "qty": 1}},
        ],
        "catalog": [
            {"sku": "A", "name": "사과 아주아주긴이름입니다", "kind": "food"},
            {"sku": "B", "name": "우유", "kind": "food"},
            {"sku": "C", "name": "비싼것", "kind": "food"},
            {"sku": "D", "name": "이미두개", "kind": "food"},
            {"sku": "G", "name": "커튼", "kind": "goods"},
        ],
        "units": [
            {"sku": "D", "expired": False},
            {"sku": "D", "expired": False},
        ],
    }
    out = run({"fixture": fx}, kit)
    plan = out["plan"]
    skus = [p["sku"] for p in plan]
    assert skus == ["A"], skus
    a = plan[0]
    assert a["sold"] == 3, a
    assert a["median"] == 11000, a
    assert a["max_unit_cost"] == int((11000 * 0.99 - 210) / 1.1), a
    assert len(a["name"]) <= 12, a
    return True
