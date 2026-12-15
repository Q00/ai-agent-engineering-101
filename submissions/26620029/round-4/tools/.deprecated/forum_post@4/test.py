def test(run,kit):
 if kit.testing:return {'posted':False}
 r=run({},kit)
 assert r.get('posted') is True or r.get('reason')=='no_inventory' or 'wait' in r
 return 'ok'
