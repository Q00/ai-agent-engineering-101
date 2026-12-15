def test(run, kit):
    r=run({},kit)
    assert r['ok'] is True
    assert r['recorded'][0]['sku']=='G0176d541'
