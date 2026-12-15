def test(run,kit):
    base={'sku':'S','qty':1,'units':[{'sku':'S','cost':1000}],'buyer_type':'agent','reference_sku':'S','reference_qty':1,'reference_price':1000}
    r=run(base,kit); assert r['minimum']==1341 and r['initial_price']>r['minimum'] and r['alpha_bps']%50==0
    assert not run(dict(base,offer=1340),kit)['offer_meets_minimum']
    assert run(dict(base,offer=1341),kit)['offer_meets_minimum']
    assert run(dict(base,units=[]),kit)['error']=='stock_or_sku_mismatch'
    assert run(dict(base,units=[{'sku':'OTHER','cost':1000}]),kit)['error']=='stock_or_sku_mismatch'
    assert run(dict(base,reference_qty=2),kit)['initial_price_error']=='invalid_reference'
    assert run(dict(base,buyer_type='unknown'),kit)['error']=='unverified_type'
    assert run(dict(base,buyer_type='customer'),kit)['minimum']==1333