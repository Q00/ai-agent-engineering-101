def test(run, kit):
    q = run({"skus":["Gtest"], "qty":1}, kit)
    assert q.get("ok") and q.get("mode") == "quote"
    a = run({"skus":["Gtest"], "qty":1, "live":True}, kit)
    assert not a.get("ok") and "authorization" in a.get("error", "")
    b = run({"skus":["Gtest"], "qty":0}, kit)
    assert not b.get("ok")
    c = run({"skus":["Gtest"], "qty":{"Other":1}}, kit)
    assert not c.get("ok")
