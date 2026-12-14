def test(run,kit):
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v2'
 assert run({'text':'뭐 파세요?','mock_inventory':{'units':[]}},kit)['state']=='input_required'
