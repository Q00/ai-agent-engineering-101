def test(run, kit):
    r = run({"skus":["G159be1f8"],"qty":1}, kit)
    assert isinstance(r, dict) and r.get("ok") is True
    r = run({"skus":["G159be1f8"],"qty":1,"live":True}, kit)
    assert r.get("ok") is False
    r = run({"skus":[],"qty":1}, kit)
    assert r.get("ok") is False
