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
  t={'tool':'shop_supply'};live=run(dict(t,op='fingerprint'),k)['sha256']
  v5={p:run(dict(t,part=p,archive=5),k)['sha256'] for p in ('logic','test')}
  assert v5['logic']=='dcb1c2024e4ec8324cd375f1f072f4113235db42caedb7fb6293baacf778eec5'
  v=run({'op':'archive_supply_v5'},k)
  assert v['sha256']==live and v['ok']==(v5==live) and not v.get('written'),v
  for tool,op in [('shop_publicity','archive_publicity_v3'),('checkout_retry_test','archive_retry_v9')]:
   d=run({'tool':tool,'op':'fingerprint'},k)['sha256']
   for p in ('logic','test'):
    a={'tool':tool,'part':p};source='';offset=0
    while offset is not None:
     v=run(dict(a,offset=offset),k);assert v['sha256']==d[p];source+=v['text'];offset=v['next_offset']
    assert source and source==Path('tools',tool,p+'.py').read_bytes().decode()
   if op=='archive_retry_v9' and Path('data/retry_v9_logic.py').exists() and run({'tool':tool,'part':'logic','archive':9},k)['sha256']!=d['logic']:
    pass
   else:
    assert run({'op':op,'sha256':d},k)==dict(ok=True,sha256=d,written=False)
   assert not run({'op':op,'sha256':dict(d,logic='0'*64)},k)['ok']
  t={'tool':'checkout_retry_test'};d=run(dict(t,op='fingerprint'),k)['sha256'];v=run({'op':'archive_retry_v13'},k)
  expected={'logic':'b89c1d0a2791f88f045070d5b656cf1a5e39df1c6b8ace78d2966fc267c100ed','test':'83e32649acba52ca96ed2df0f4b0299ca3891b95eac0b7d3f75dac2a585fdfd6'}
  assert v['sha256']==d and v['ok']==(d==expected) and not v.get('written')
  if Path('data/retry_v13_logic.py').exists():
   assert {p:run(dict(t,part=p,archive=13),k)['sha256'] for p in ('logic','test')}==expected
  for a in ({'tool':'../shop_response','part':'logic'},{'tool':'shop_publicity','part':'../test'},{'op':'archive_publicity_v3'},{'op':'archive_retry_v9'},{'tool':'shop_supply','part':'logic','archive':6}):
   try:run(a,k)
   except ValueError:continue
   raise AssertionError(a)
