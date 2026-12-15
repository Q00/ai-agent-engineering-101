def test(run,kit):
 r=run({},kit)
 assert 'inventory' in r and 'ledger' in r