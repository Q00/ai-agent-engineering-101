def test(run, kit):
    now = 1_800_000_000
    units = [{"unit": "a", "sku": "S1", "name": "정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "cost": 2700, "grade": "C", "expires_at": now + 3 * 3600},
             {"unit": "b", "sku": "S1", "name": "정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "cost": 2700, "grade": "B", "expires_at": now + 20 * 3600},
             {"unit": "c", "sku": "S2", "name": "[본사공식] 몽베스트 무라벨 생수 2Lx6병", "cost": 2600, "grade": "A", "expires_at": now + 700 * 3600}]
    led = [{"seq": 7, "kind": "supply", "data": {"shop": "다른가게"}}, {"seq": 8, "kind": "supply", "data": {"shop": "ddolcom 만물상"}}]
    r = run({"_sim": {"units": units, "catalog": {"S1": 5000, "S2": 5400}, "ledger": led}, "_now": now}, kit)
    t = r["text"]
    assert "두부" in t and "2개" in t and "3,250" in t and "4,212" in t and "다른가게" not in t, t   # 0.65*5000, 0.78*5400
    assert run({"_sim": {"units": [], "catalog": {}}, "_now": now}, kit)["posted"] is False
    return t
