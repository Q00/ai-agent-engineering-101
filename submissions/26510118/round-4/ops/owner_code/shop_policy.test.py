import logic as m
from copy import deepcopy
from unittest.mock import patch

def test(run,kit):
 assert kit.testing
 with patch.object(m,'P',None),patch.object(m,'save',side_effect=AssertionError('test I/O')),patch.object(m,'load',side_effect=AssertionError('test I/O')):
  for op in ('get','init','change','record_owner_lock','record_owner_lock_5m'):
   assert run({'op':op},kit)=={'ok':False,'error':'policy_io_disabled_in_test'}
 key='stock_cost_cap';assert m.L[key]==(6000000,2000000,10000000)
 d=m.initial();assert d['fixed']==m.F and not d['history']
 for k,(x,a,b) in m.L.items():
  assert d['adjustable'][k]==x and m.valid(k,a) and m.valid(k,b) and not m.valid(k,a-1) and not m.valid(k,b+1) and not m.valid(k,True)
 sku='G0667d440';r=m.R;good={sku:{'target':3,'expected_price':1}};assert m.valid(r,good) and m.valid(r,{})
 for t in (0,4,True):assert not m.valid(r,{sku:{'target':t,'expected_price':1}})
 assert not m.valid(r,{sku:{'target':1,'expected_price':True}}) and not m.valid('display_skus',['X','X'])
 d['adjustable'][key]=4500000;d['adjustable'][r]=good
 assert m.owner(d,'a') and not m.owner(d,'b') and m.owner_5m(d,'c') and not m.owner_5m(d,'d')
 assert m.change(d,{key:6000000},'approved','e') and not m.change(d,{key:6000000},'approved','f')
 assert m.validate(d) is d and d['fixed'][m.K]==300 and d['adjustable'][r]==good
 assert m.view(d)['last_change']['changes']=={key:{'before':4500000,'after':6000000}}
 before=deepcopy(d)
 try:m.change(d,{key:10000001,r:{}},'invalid','g')
 except ValueError as e:assert str(e)=='invalid_adjustment'
 else:raise AssertionError('out of range')
 assert before==d and len(d['history'])==3
