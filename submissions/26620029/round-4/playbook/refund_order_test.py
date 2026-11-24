import json, pathlib


def test(run, kit):
    me = kit.address("shop")
    pathlib.Path("state/refunds.test.json").unlink(missing_ok=True)
    # 1. a made-up order: the real ledger has no settlement for it
    r = run({"order": "o-000000000000", "max_pages": 2}, kit)
    assert r["ok"] is False and r["why"], r
    # 2. a warranty case, fed by the test: refund = amount - shop_fee, to the wallet that paid
    payer = "0x" + "ab" * 20
    settle = {"order": "o-t1", "amount": 20900, "shop_fee": 419, "warranty_hours": 24, "tx_hash": "0x01"}
    sim = {"settle": settle, "broken": {"order": "o-t1", "hours_after_sale": 0.2},
           "tx": {"hash": "0x01", "to": me, "from": payer}, "receipt": {"status": "0x1"}, "balance": 5000000}
    ok = run({"order": "o-t1", "simulate": sim}, kit)
    assert ok["ok"] and ok["sent"] and ok["refund"] == 20481 and ok["to"] == payer, ok
    # 3. the same order again is refused: never send twice
    again = run({"order": "o-t1", "simulate": sim}, kit)
    assert again["ok"] is False and "already" in again, again
    # 4. outside warranty, wrong payer address, paid to another wallet, big refund without approval
    s2 = dict(sim, broken={"hours_after_sale": 30})
    assert run({"order": "o-t2", "simulate": s2}, kit)["ok"] is False
    assert run({"order": "o-t3", "simulate": sim, "customer_address": "0x" + "cd" * 20}, kit)["ok"] is False
    s4 = dict(sim, tx={"hash": "0x01", "to": "0x" + "ef" * 20, "from": payer})
    assert run({"order": "o-t4", "simulate": s4}, kit)["ok"] is False
    s5 = dict(sim, settle=dict(settle, amount=1500000, shop_fee=15210))
    big = run({"order": "o-t5", "simulate": s5}, kit)
    assert big["ok"] is False and big["ask_person"], big
    assert run({"order": "o-t5", "simulate": s5, "person_approved": True}, kit)["ok"]
    pathlib.Path("state/refunds.test.json").unlink(missing_ok=True)
    return {"refund_example": ok["refund"], "real_ledger_check": r["why"][0]}
