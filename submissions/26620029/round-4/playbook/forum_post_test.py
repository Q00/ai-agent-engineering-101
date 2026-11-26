def test(run, kit):
    now = 1_800_000_000
    units = [{"unit": "a", "sku": "S1", "name": "정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "cost": 2700, "grade": "C", "expires_at": now + 3 * 3600},
             {"unit": "b", "sku": "S1", "name": "정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "cost": 2700, "grade": "B", "expires_at": now + 20 * 3600},
             {"unit": "c", "sku": "S2", "name": "[본사공식] 몽베스트 무라벨 생수 2Lx6병", "cost": 2600, "grade": "A", "expires_at": now + 700 * 3600}]
    led = [{"seq": 7, "kind": "supply", "data": {"shop": "다른가게"}}, {"seq": 8, "kind": "supply", "data": {"shop": "ddolcom 만물상", "total": 1762}},
           {"seq": 9, "kind": "settle", "data": {"shop": kit.shop_url, "buyer": "손님-1234", "name": "무농약 산소 콩나물 1kg", "amount": 3575}}]
    import json as _j, pathlib as _p
    rp = _p.Path("state/replies_test.json"); rp.parent.mkdir(exist_ok=True)
    rp.write_text(_j.dumps([{"thread": 7, "text": "정정합니다"}], ensure_ascii=False), encoding="utf-8")
    rr = run({"_sim": {"units": units, "catalog": {"S1": 5000}, "ledger": []}, "_now": now, "_replies": str(rp)}, kit)
    assert rr.get("reply_to") == 7 and rr["text"] == "정정합니다", rr           # a pending reply goes before the regular post
    rp.unlink()
    r = run({"_sim": {"units": units, "catalog": {"S1": 5000, "S2": 5400}, "ledger": led}, "_now": now}, kit)
    t = r["text"]
    assert "곧 기한" in t and "두부" in t and "2개" in t and "SKU S1" in t and "1,750" in t and "다른가게" not in t, t   # 3 h left: 0.45*5000, the expiring post first
    assert run({"_sim": {"units": [], "catalog": {}}, "_now": now}, kit)["posted"] is False
    import json, pathlib
    pathlib.Path("state").mkdir(exist_ok=True); pathlib.Path("state/forum_post.json").write_text(json.dumps({"i": 3}))   # topic 3: 판매 기록
    s = run({"_sim": {"units": units[2:], "catalog": {"S2": 5400}, "ledger": led}, "_now": now}, kit)
    assert s["refs"] == [] and "#9" in s["text"] and "3,575" in s["text"] and "손님-1234" not in s["text"] and "1,762" not in s["text"], s
    pathlib.Path("state/forum_post.json").unlink()
    return t
