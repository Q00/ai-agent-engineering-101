def test(run, kit):
 units=[{'sku':'G00327e80','kind':'goods','name':'소파 다우닝 4인 천연가죽','grade':'A','list_price':280000},{'sku':'G000f6cda','kind':'goods','name':'암막커튼 540x230cm','grade':'B','list_price':35000}]
 r=run({'test_units':units,'test_goods':True,'test_plan':{},'test_prices':{},'test_tuning':{}},kit)
 assert r.get('ok'), r
 t=r['text']
 assert len(t)<=240, len(t)
 assert '보증 없음' in t and '반품 없음' in t, t
 assert '72시간' in t and '280,000' in t and '35,000' in t, t
 assert '보관비' in t, t
 assert r.get('mode')=='goods', r
