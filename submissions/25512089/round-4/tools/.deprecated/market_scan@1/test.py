def test(run, kit):
    r=run({},kit)
    assert r['count']==5
    assert len(r['products'])==5
    assert all('water' not in p['sku'].lower() for p in r['products'])
    assert [p['sales_count'] for p in r['products']]==sorted([p['sales_count'] for p in r['products']],reverse=True)
    assert r['products'][0]['sku']=='rice-10kg'
    assert r['products'][0]['estimated_profit']==2800
    assert 'estimated_profit' not in r['products'][3]
