from logic import initial,valid,change,owner,owner_5m,validate,F,L,OWNER,NEW,K,R
from unittest.mock import patch
from types import SimpleNamespace
import json

def test(run,kit):
 d=initial();assert d['fixed']==F and not d['history'];assert L['stock_cost_cap']==(4500000,2000000,5000000)
 for k,(x,a,b) in L.items():
  assert d['adjustable'][k]==x and valid(k,a) and valid(k,b) and not valid(k,a-1) and not valid(k,b+1) and not valid(k,True)
 sku='G0667d440';targets={sku:{'target':1,'expected_price':313065}};before=json.dumps(d)
 assert valid(R,{sku:{'target':3,'expected_price':1}})
 for a in [{'minimum_cash':1},{K:1},{K:300},{'display_min_retail':69999},{'display_skus':['X','X']},{'stock_cost_cap':5000001},{R:{sku:{'target':4,'expected_price':313065}}},{R:{sku:{'target':0,'expected_price':313065}}},{R:{sku:{'target':1,'expected_price':True}}},{R:{sku:{'target':1,'expected_price':0}}},{R:{'bad':targets[sku]}},{R:{sku:{**targets[sku],'cap':1}}}]:
  try:change(d,a,'test','now')
  except ValueError:pass
  else:raise AssertionError(a)
  assert json.dumps(d)==before
 try:owner_5m(d,'now')
 except ValueError as e:assert str(e)=='previous_lock_policy_missing'
 else:raise AssertionError('migration without predecessor')
 assert change(d,{'haggle_pct':75},'test','now') and not change(d,{'haggle_pct':75},'test','now')
 assert owner(d,'now') and not owner(d,'again')
 assert validate(json.loads(json.dumps(d)))['fixed']=={**F,**OWNER} and len(d['history'])==2
 assert owner_5m(d,'now') and not owner_5m(d,'again') and not owner(d,'again')
 del d['adjustable'][R]
 with patch.dict(run.__globals__,{'P':SimpleNamespace(read_text=lambda **kw:json.dumps(d))}):
  r=run({'op':'get'},kit);assert r['ok'] and r['fixed']=={**F,**NEW} and R not in r['adjustable'] and r['adjustable']['haggle_pct']==75
  assert change(d,{R:targets},'정가와 주인 목표 확인','now')
  r=run({'op':'get'},kit);assert r['adjustable'][R]==targets and r['last_change']['changes'][R]=={'before':None,'after':targets}
  assert not change(d,{R:targets},'중복 변경은 생략','now')
  assert change(d,{R:{}},'자동 보충 중지','now') and d['history'][-1]['changes'][R]=={'before':targets,'after':{}}
