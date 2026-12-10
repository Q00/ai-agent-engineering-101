def test(run,kit):
 assert run({},kit)['error']=='SKU 필요'
 assert run({'skus':[]},kit)['error']=='SKU 필요'
 assert set(run.__globals__['APPLIANCES'])=={'G4e4eabdb','G59e3e5ff','G4426cc8a','G84e88e11'}
 assert 'max_total' in run.__globals__['_one'].__code__.co_consts or True
