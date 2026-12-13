from logic import initial,valid,change,owner,owner_5m,validate,F,L,OWNER,NEW,K
import json

def test(run,kit):
 d=initial(); assert d['fixed']==F and not d['history']
 assert L['stock_cost_cap']==(4500000,2000000,5000000)
 for k,(x,a,b) in L.items():
  assert d['adjustable'][k]==x and valid(k,a) and valid(k,b) and not valid(k,a-1) and not valid(k,b+1) and not valid(k,True)
 for a in [{'minimum_cash':1},{K:1},{K:300},{'display_min_retail':69999},{'display_skus':['X','X']},{'stock_cost_cap':5000001}]:
  try: change(d,a,'test','now')
  except ValueError: pass
  else: raise AssertionError(a)
 try: owner_5m(d,'now')
 except ValueError as e: assert str(e)=='previous_lock_policy_missing'
 else: raise AssertionError('migration without predecessor')
 assert change(d,{'haggle_pct':75},'test','now') and not change(d,{'haggle_pct':75},'test','now')
 assert owner(d,'now') and not owner(d,'again')
 before=validate(json.loads(json.dumps(d)))
 assert before['fixed']=={**F,**OWNER} and before['adjustable']['haggle_pct']==75 and len(before['history'])==2
 assert owner_5m(d,'now') and not owner_5m(d,'again') and not owner(d,'again')
 d['adjustable']['stock_cost_cap']=3000000
 validate(d)
 assert change(d,{'stock_cost_cap':4500000},'spec 1.4','now')
 after=validate(json.loads(json.dumps(d)))
 assert after['fixed']=={**F,**NEW} and after['adjustable']['haggle_pct']==75
 assert after['history'][-1]['changes']=={'stock_cost_cap':{'before':3000000,'after':4500000}}
