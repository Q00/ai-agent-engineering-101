def test(run,kit):
    assert run({"mode":"quote","sku":"Ge7c7a1f6","qty":1},kit)["status"]=="blocked"
    assert run({"mode":"execute","sku":"Ge7c7a1f6","qty":1,"go":True,"max_tokrw":100},kit)["status"]=="blocked"