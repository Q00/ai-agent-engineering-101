def test(run,kit):
    r=run({"skus":["G159be1f8"],"qty":1},kit)
    assert r.get("ok") is False and "expected_sale_price" in r.get("error","")
    r=run({"skus":["G159be1f8"],"qty":1,"expected_sale_price":999999},kit)
    assert isinstance(r,dict)
