from pathlib import Path
from unittest.mock import patch

def test(run,k):
 original=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(c in mode for c in 'wax+')
  return original(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly),patch('httpx.Client.request',side_effect=AssertionError('network forbidden')):
  for op,n in [('pickup_122',3),('address_only',2),('chair_excludes_sofa',1)]:
   v=run({'op':op},k)
   assert v['ok'] and v['parse_stubbed'] and v['deploy_ready'] is False and type(v['regression_pass']) is bool
   assert len(v['actual']['turns'])==len(v['absent']['turns'])==n
   assert all(0<=x['new_signatures']<=1 and x['new_signatures']==x['new_issue_events'] for key in ('actual','absent','stress') for x in v[key]['turns']),v
   if op=='address_only':assert v['stress']['seeded'],v
   if op=='pickup_122':assert v['fixture_valid'] and v['positive_control']['exact'] and v['absent_control']['new_signatures']==0,v
  v=run({'op':'signature_rejected'},k)
  assert v['actual']['exact_first'] and v['actual']['same_third'] and v['control']['same_second'],v
