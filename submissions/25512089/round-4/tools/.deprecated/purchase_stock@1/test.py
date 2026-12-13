def test(run, kit):
    r = run({"skus":["G159be1f8"],"qty":1}, kit)
    assert isinstance(r, dict)
    assert r.get("payment_sent") is not True or r.get("ok") is False
