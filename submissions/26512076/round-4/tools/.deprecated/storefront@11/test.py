def test(run, kit):
    o=run({'text':'구매 요청','data':{}},kit)
    assert o['state']=='completed'
    assert o['data']['checkout_jwt']
    assert o['data']['sku']=='G0026722f'
    assert o['data']['unit_id']=='u-test'
    assert o['data']['price_credits']==3200
