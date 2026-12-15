def test(run, kit):
    r=run({'sku':'G0176d541','name':'테스트','unit':'u-test','grade':'A','price':12900,'quantity':1,'purchase_method':'합의 후 결제'},kit)
    assert r['ok'] is True
    assert r['recorded'][0]['unit']=='u-test'
    assert r['recorded'][0]['grade']=='A'
