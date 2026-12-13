from pathlib import Path
from unittest.mock import patch

def test(run,k):
 assert k.testing
 opened=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(c in mode for c in 'wax+')
  return opened(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly):
  assert run({'part':'logic','archive':12},k)['sha256']=='8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33'
  assert run({'part':'test','archive':13},k)['text'] and run({'part':'logic','archive':True},k)['text']
  assert run({'tool':'shop_supply','part':'logic'},k)['text']
  v=run({'op':'archive_supply_v5'},k);assert v['ok'] and not v['written'],v
  d=run({'tool':'shop_publicity','op':'fingerprint'},k)['sha256'];assert run({'tool':'shop_publicity','part':'test'},k)['sha256']==d['test']
  assert run({'op':'archive_publicity_v3','sha256':d},k)==dict(ok=True,sha256=d,written=False)
  assert not run({'op':'archive_publicity_v3','sha256':dict(d,logic='0'*64)},k)['ok']
  for a in ({'tool':'../shop_response','part':'logic'},{'tool':'shop_publicity','part':'../test'},{'op':'archive_publicity_v3'},{'tool':'shop_supply','part':'logic','archive':6}):
   try:run(a,k)
   except ValueError:continue
   raise AssertionError(a)
 return True
