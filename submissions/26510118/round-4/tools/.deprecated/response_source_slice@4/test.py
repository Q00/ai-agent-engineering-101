def test(run,k):
 v=run({'op':'fingerprint'},k);assert v['testing'] is True
 for p,f in v['files'].items():
  assert f['bytes']>0 and f['sha256']==run({'part':p},k)['sha256']
 return v
