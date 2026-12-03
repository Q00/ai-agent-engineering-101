def test(run, kit):
    r=run({'sku':'G08f8a849','held':['G02f9f99']},kit)
    assert r['ok'] and r['complement_sku']=='G02f9f99' and r['discount_percent']==3
    r=run({'sku':'unknown','held':['x']},kit)
    assert r['complement_sku'] is None
