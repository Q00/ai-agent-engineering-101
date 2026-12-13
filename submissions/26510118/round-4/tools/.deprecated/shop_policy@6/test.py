import logic as m
from unittest.mock import patch
from pathlib import Path
import fcntl

def test(run,kit):
 key='stock_cost_cap';assert m.L[key]==(6000000,2000000,7000000)
 d=m.initial();assert d['fixed']==m.F and not d['history']
 for k,(x,a,b) in m.L.items():
  assert d['adjustable'][k]==x and m.valid(k,a) and m.valid(k,b) and not m.valid(k,a-1) and not m.valid(k,b+1) and not m.valid(k,True)
 sku='G0667d440';r=m.R;good={sku:{'target':3,'expected_price':1}};assert m.valid(r,good) and m.valid(r,{})
 for t in (0,4,True):assert not m.valid(r,{sku:{'target':t,'expected_price':1}})
 assert not m.valid(r,{sku:{'target':1,'expected_price':True}}) and not m.valid('display_skus',['X','X'])
 with patch.object(m,'P',Path('data/policy.json')):
  d['adjustable'][key]=4500000;d['adjustable'][r]=good
  assert m.owner(d,'a') and not m.owner(d,'b') and m.owner_5m(d,'c') and not m.owner_5m(d,'d')
  assert m.validate(d) is d
  m.P.parent.mkdir(exist_ok=True);m.save(d)
  before=run({'op':'get'},kit);assert before['adjustable'][key]==4500000
  for changes in ({key:7000001},{'minimum_cash':1},{m.K:1},{key:1999999}):
   assert run({'op':'change','changes':changes,'reason':'test'},kit)['error']=='invalid_adjustment'
  assert run({'op':'get'},kit)==before
  args={'op':'change','changes':{key:6000000},'reason':'v2.2'}
  with m.P.with_suffix('.lock').open('a') as f:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   assert run(args,kit)['error']=='policy_busy'
  out=run(args,kit);assert out['ok'] and out['updated'] and out['last_change']['changes']=={key:{'before':4500000,'after':6000000}}
  assert out['fixed']==before['fixed'] and out['adjustable'][r]==good and out['history_count']==before['history_count']+1
  assert not run(args,kit)['updated'] and run({'op':'get'},kit)['adjustable'][key]==6000000
