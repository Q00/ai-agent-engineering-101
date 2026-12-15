def test(run,kit):
 if kit.testing:return {'posted':False}
 r=run({},kit)
 assert r.get('posted') is True or r.get('reason')=='no_inventory'
 if r.get('posted'):
  assert '다른 가게' not in r['text']
  assert r['unit_count']==len(r['text'].split('; ')) if r['unit_count'] else True
 return 'ok'
