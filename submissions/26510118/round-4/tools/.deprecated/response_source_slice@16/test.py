from pathlib import Path
from unittest.mock import patch

def test(run,k):
 assert k.testing
 real=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(c in mode for c in 'wax+')
  return real(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly):
  expected=run({'op':'fingerprint','tool':'checkout_retry_test'},k)['sha256']
  out=run({'op':'archive_retry_v16'},k)
  assert out['sha256']==expected and out['ok']==(expected['logic']=='86f1dc2c4c53ea0066432c297cb52c8ec105d64112933e2a05ca7f732dd0751c' and expected['test']=='71db403d3407b16b308190ddd81a5ab3563b5cb550e75db5a709ac8cd8718e67') and not out.get('written')
  base=run({'op':'archive_v16'},k)
  assert base['ok'] and base['sha256']==run({'op':'fingerprint'},k)['sha256'] and not base['written']
  for tool,ver in [('shop_response',12),('shop_response',13),('checkout_retry_test',15),('shop_supply',5)]:
   for part in ('logic','test'):assert run(dict(tool=tool,archive=ver,part=part),k)['text']
