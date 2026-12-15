def test(run,kit):
 assert 'error' in run({'sku':'bad'},kit)
 r=run({'sku':'G0026722f'},kit)
 assert 'checkout_jwt' in r.get('data',{}) or r.get('error')=='재고 없음'