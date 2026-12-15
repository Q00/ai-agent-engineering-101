def test(run,kit):
 r=run({'refresh':True},kit)
 assert r['status']=='ok'
 assert isinstance(r['errors'],list)
 assert isinstance(r['units'],int) and isinstance(r['catalog'],int)
 assert 'money.gas_reserve_wei unavailable' in r['errors']
