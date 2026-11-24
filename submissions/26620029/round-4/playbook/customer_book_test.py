import pathlib

ME = "https://example.test/shop/ddolcom"


def test(run, kit):
    pathlib.Path("state/customers.test.json").unlink(missing_ok=True)
    # the real ledger answers in the shape the tool reads
    real = run({"action": "sync", "max_pages": 1}, kit)
    assert real["ok"] and real["read"] > 0, real
    pathlib.Path("state/customers.test.json").unlink(missing_ok=True)
    h = 3600.0
    rows = [
        {"seq": 1, "ts": 0 * h, "round": 4, "kind": "settle", "data": {"shop": ME, "buyer": "박종자-1a2b", "order": "o-1", "sku": "EGG", "name": "계란 30구", "amount": 9000, "grade": "A", "warranty_hours": 0, "tx_hash": "0x1"}},
        {"seq": 2, "ts": 10 * h, "round": 4, "kind": "settle", "data": {"shop": ME, "buyer": "박종자-1a2b", "order": "o-2", "sku": "EGG", "name": "계란 30구", "amount": 9000, "grade": "A", "warranty_hours": 0, "tx_hash": "0x2"}},
        {"seq": 3, "ts": 11 * h, "round": 4, "kind": "settle", "data": {"shop": "https://other/shop", "buyer": "박종자-1a2b", "order": "o-9", "sku": "X", "name": "남의 가게", "amount": 1}},
        {"seq": 4, "ts": 12 * h, "round": 4, "kind": "broken", "data": {"shop": ME, "buyer": "박종자-1a2b", "order": "o-2", "hours_after_sale": 2, "warranty_hours": 0}},
    ]
    s = run({"action": "sync", "rows": rows, "shop_url": ME}, kit)
    assert s["added"] == 3, s
    assert run({"action": "sync", "rows": rows, "shop_url": ME}, kit)["added"] == 0      # folding twice adds nothing
    run({"action": "remember", "name": "박종자-1a2b", "household": "부부 2인", "needs_by": "사흘", "note": "손주가 주말에 온다", "now": 12 * h}, kit)
    c = run({"action": "recall", "name": "박종자-1a2b", "now": 13 * h}, kit)
    assert c["known"] and c["visits"] == 2 and c["spent"] == 18000 and c["said"]["household"] == "부부 2인", c
    assert "고장" in c["opener"] and c["verified"], c
    d = run({"action": "due", "now": 19 * h}, kit)["due"]
    assert d and d[0]["item"] == "계란 30구" and d[0]["usual_gap_h"] == 10.0, d
    assert run({"action": "due", "now": 12 * h}, kit)["due"] == []
    new = run({"action": "recall", "name": "처음손님"}, kit)
    assert new["known"] is False and "식구" in new["opener"]
    pathlib.Path("state/customers.test.json").unlink(missing_ok=True)
    return {"real_rows_read": real["read"], "opener": c["opener"], "due": d[0]}
