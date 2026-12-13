from logic import initial,valid,change,owner,owner_5m,validate,F,L,OWNER,NEW,K
import json

def test(run,kit):
 d=initial(); assert d['fixed']==F and not d['history']
 for k,(x,a,b) in L.items():
  assert d['adjustable'][k]==x and valid(k,a) and valid(k,b) and not valid(k,a-1) and not valid(k,b+1) and not valid(k,True)
 for a in [{'minimum_cash':1},{K:1},{K:300},{'display_min_retail':69999},{'display_skus':['X','X']}]:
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
 after=validate(json.loads(json.dumps(d)))
 assert after['fixed']=={**before['fixed'],K:300}=={**F,**NEW} and after['adjustable']==before['adjustable']
 assert after['history'][-1]['changes']=={K:{'before':900,'after':300}}
 after['fixed'][K]=301
 try: validate(after)
 except ValueError: pass
 else: raise AssertionError('unexpected lock duration accepted')
 assert run({'op':'other'},kit)['error']=='invalid_op'
 x=run({'op':'get'},kit); assert x['ok'] or x.get('error')=='not_initialized'
