def test(run,kit):
 holder={'sku':'G0026722f','unit':'u-holder','grade':'B'}
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v4'
 result=run({'text':'키친타월 걸이 1개 구매하고 싶어요','mock_inventory':{'units':[holder]}},kit)
 assert result['state']=='completed' and result['data']['checkout_jwt']