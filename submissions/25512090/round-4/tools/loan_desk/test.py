import os

def test(run, kit):
    p = "loan_ledger_test.json"
    if os.path.exists(p):
        os.remove(p)
    addr = "0x70E708A7264e1F4e98acb3d313be1815841fd616"
    r = run({"borrower": "test_shop", "address": addr, "principal": 100, "rate": 0.05, "days": 7, "max_outstanding": 1000, "ledger_path": p}, kit)
    assert r.get("ok") is True, r
    assert r["loan"]["status"] == "outstanding"
    assert r["loan"]["interest"] == 5, r
    r2 = run({"borrower": "test_shop", "address": addr, "principal": 100, "rate": 0.05, "ledger_path": p}, kit)
    assert r2.get("ok") is False, r2
    os.remove(p)
    return True
