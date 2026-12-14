def test(run,kit):
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v2'
 x={'sku':'G0026722f','unit':'u','grade':'B'}
 assert run({'text':'뭐 파세요?','mock_inventory':{'units':[x]}},kit)['state']=='input_required'
 assert run({'text':'키친타월걸이 하나 살게요','mock_inventory':{'units':[x]}},kit)['state']=='completed'
