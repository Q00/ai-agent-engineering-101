def test(run, kit):
    a = run({"skus":["Gtest"],"qty":1}, kit)
    assert a["ok"] and a["mode"] == "quote"
    b = run({"skus":["Gtest"],"qty":1,"live":True}, kit)
    assert not b["ok"] and "authorization" in b["error"]
    c = run({"skus":["Gtest"],"qty":0}, kit)
    assert not c["ok"]
