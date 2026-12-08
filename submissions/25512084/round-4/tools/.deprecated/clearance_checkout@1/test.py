def test(run,kit):
    r=run({'sku':'G02595b69','price':8300},kit)
    assert r['ok'] is True and r['issued'] is False and r['price']==8300
    assert run({'sku':'G02595b69','price':'잘못된 가격'},kit)['ok'] is False
    assert run({'sku':'','price':8300},kit)['ok'] is False
