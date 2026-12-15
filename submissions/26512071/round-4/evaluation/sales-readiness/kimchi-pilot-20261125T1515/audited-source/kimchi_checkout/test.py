def test(run, kit):
    assert run({'sku':'BAD','qty':1,'quote':{}},kit)['ok'] is False
    q={'quote_id':'q1','sku':'G02f9f99c','qty':1,'total':1000,'currency':'credits','pay':{'to':'0x1','wei':'1000000000000000000','data':'0x00'},'expires_at':9999999999,'units':[{'unit':'u1','sku':'G02f9f99c','kind':'food','expires_at':9999999999,'cert':{'cert':{'unit':'u1','sku':'G02f9f99c'},'sig':'x'}}]}
    r=run({'sku':'G02f9f99c','qty':1,'quote':q},kit)
    assert r['ok'] is True and r['purchase_authorized'] is False
