from pathlib import Path
from unittest.mock import patch

def test(run,k):
 assert k.testing
 real=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(c in mode for c in 'wax+')
  return real(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly):
  base=run({'op':'archive_v16'},k)
  assert base['ok'] and base['sha256']==run({'op':'fingerprint'},k)['sha256'] and not base['written']
  for a in [{'archive':True},{'archive':12},{'archive':13},{'archive':16},{'tool':'shop_supply','archive':5},{'tool':'shop_publicity','archive':True},{'tool':'checkout_retry_test','archive':16}]:
   for part in ('logic','test'):
    x=run(dict(a,part=part),k);assert x['ok'] and x['text'] and len(x['text'])<=3000
  f='data/response_v16_logic.py'
  a=dict(op='search',q=r'^\s*(?:from |import |def )',regex=True,file=f,context=1,limit=1)
  x=run(a,k);m=x['matches'][0];assert m['file']==f and x['next_after']['line']==m['line'] and any(r['line']==m['line'] for r in m['lines'])
  assert run(dict(a,after=x['next_after']),k)['matches'][0]['line']>m['line']
  assert run(dict(op='search',q='def run(',file='tools/shop_response/logic.py'),k)['matches']
  for invalid in [dict(file='../spec.md'),dict(file='data/policy.json'),dict(q='(',regex=True)]:
   try:run(dict(dict(op='search',q='def'),**invalid),k)
   except ValueError:pass
   else:raise AssertionError('invalid search accepted')
