def test(run,kit):
 r=run({'summary':True},kit)
 assert 'ledger' in r and 'sku_count' in r
 r=run({},kit)
 assert 'inventory' in r and 'ledger' in r