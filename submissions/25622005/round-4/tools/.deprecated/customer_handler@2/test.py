def test(run,kit):
 x=run({'text':'SKU1 구매'},kit)
 assert x['state']=='completed' and x['data']['checkout_jwt'] and x['data']['sku']=='SKU1'
