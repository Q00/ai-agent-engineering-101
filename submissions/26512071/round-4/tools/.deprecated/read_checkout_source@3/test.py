def test(run, kit):
    r = run({"file": "tools/.deprecated/kimchi_customer_checkout@4/test.py", "offset": 0, "limit": 1}, kit)
    assert r.get("ok") is False
    r = run({"file": "tools/.deprecated/../secret.py", "offset": 0, "limit": 1}, kit)
    assert r.get("ok") is False
    r = run({"file": "tools/.deprecated/kimchi_customer_checkout@4/logic.py", "offset": -1, "limit": 1}, kit)
    assert r.get("ok") is False
    r = run({"file": "tools/.deprecated/kimchi_customer_checkout@4/logic.py", "offset": 0, "limit": 4001}, kit)
    assert r.get("ok") is False
    r = run({"file": "tools/.deprecated/kimchi_customer_checkout@4/logic.py", "offset": "0", "limit": 1}, kit)
    assert r.get("ok") is False
