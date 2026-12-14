def test(run,kit):
 h={'sku':'G0026722f','unit':'u-holder','grade':'B'}
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v4'
 for x in ('키친타월 걸이 두 개 살게요','키친타월 걸이 2개 살게요'):
  r=run({'text':x,'mock_inventory':{'units':[h]}},kit); assert r['state']=='input_required' and not r.get('data')
 r=run({'text':'키친타월 걸이 1개 구매하고 싶어요','mock_inventory':{'units':[h]}},kit); assert r['state']=='completed' and r['data']['checkout_jwt']
