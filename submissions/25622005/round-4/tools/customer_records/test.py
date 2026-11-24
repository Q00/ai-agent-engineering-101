def test(run, kit):
    r=run({'op':'add','customer':'test','item':'sku','qty':1,'price':100,'task':'t'},kit)
    assert r['ok'] and r['count']>=1
    q=run({'op':'list'},kit)
    assert q['ok'] and q['count']>=1
