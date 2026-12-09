def test(run, kit):
    r=run({'text':'잘못된 요청'},kit)
    assert r.get('defer') is True and r.get('why')
    r=run({'data':{'checkout':True,'sku':'bad'}},kit)
    assert r.get('defer') is True and r.get('why')
