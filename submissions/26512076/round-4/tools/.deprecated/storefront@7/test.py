def test(run,kit):
 holder={'sku':'G0026722f','unit':'u-holder','grade':'B'}
 tea={'sku':'G0746760c','unit':'u-tea','grade':'A'}
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v3'
 assert 'G0026722f' in run({'text':'뭐 파세요?','mock_inventory':{'units':[holder]}},kit)['reply']
 assert run({'text':'둥굴레차 두 개 살게요','mock_inventory':{'units':[tea]}},kit)['state']=='input_required'
 assert run({'text':'둥굴레차 하나 살게요','mock_inventory':{'units':[tea]}},kit)['state']=='completed'