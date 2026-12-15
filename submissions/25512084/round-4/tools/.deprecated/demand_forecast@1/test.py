def test(run, kit):
    r=run({'horizon_hours':72,'holdout':1},kit)
    assert isinstance(r,dict)
    assert 'buyer_sku_forecasts' in r and 'product_ranking' in r and 'validation' in r
    assert r['validation']['method']=='chronological holdout'
