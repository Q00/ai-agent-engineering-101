from pathlib import Path
from unittest.mock import patch

def test(run,k):
 real=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(x in mode for x in 'wax+')
  return real(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly):
  old=run({'op':'expiry'},k);assert old['single']['same_unit_signed_twice'],old
  new=run({'op':'expiry','candidate':True},k);assert new['regression_pass'] and not new['deploy_ready'],new
  x=run({'op':'suite','candidate':True},k);assert len(x['passes'])==8 and not x['deploy_ready']
  for op in ('topper_payment','seller_address','zinus_queen','pickup_122','address_only','chair_excludes_sofa'):
   assert x['passes'][op],x['failures'].get(op)
  base=run({'op':'suite'},k);assert not base['passes']['topper_payment'] and not base['passes']['seller_address']
 def isolated(self,mode='r',*a,**kw):
  assert self.suffix=='.py',self
  return readonly(self,mode,*a,**kw)
 with patch.object(Path,'open',isolated):
  old=run({'op':'fridge_alternatives'},k);new=run({'op':'fridge_alternatives','candidate':True},k)
  assert not old['results']['both']['passed'] and new['regression_pass'] and not new['deploy_ready'],(old,new)
  args={'op':'fridge_alternatives','catalog':True}
  real_base=run(args,k);real_new=run(dict(args,candidate=True),k)
  for out in (real_base,real_new):
   assert out['catalog_fixture'] and not out['deploy_ready'] and len(out['results'])==7,out
   for key in ('both','only_298','only_122','swapped','all_locked','buy_298_locked'):
    assert not any(out['results'][key][v] for v in ('signs','issued','lock_writes')),out
  assert not real_base['results']['both']['passed'],real_base
  base=run({'op':'source_sales'},k);candidate=run({'op':'source_sales','candidate':True},k)
  assert base==candidate and set(base['results'])=={'12','13','14','15','16'} and base['simulated'] and not base['deploy_ready'],(base,candidate)
  assert any(row['passed'] for row in base['results'].values()),base
