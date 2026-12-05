def test(run,kit):
 r=run({'dry_run':True},kit)
 assert isinstance(r,dict)
 assert 'purchases' in r
 if r.get('ok') and r.get('purchases'):
  assert len({x.get('category') for x in r['purchases']})==len(r['purchases'])
  assert r.get('total_estimated',0)<=300000
