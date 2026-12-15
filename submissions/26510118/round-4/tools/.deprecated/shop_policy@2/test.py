from logic import initial,valid,change,owner,F,L,OWNER

def test(run,kit):
 d=initial(); assert d['fixed']==F and not d['history']
 for k,(x,a,b) in L.items():
  assert d['adjustable'][k]==x and valid(k,a) and valid(k,b) and not valid(k,a-1) and not valid(k,b+1) and not valid(k,True)
 for a in [{'minimum_cash':1},{'checkout_unknown_order_seconds':1},{'display_min_retail':69999},{'display_skus':['X','X']}]:
  try: change(d,a,'test','now')
  except ValueError: pass
  else: raise AssertionError(a)
 assert change(d,{'haggle_pct':75},'test','now') and not change(d,{'haggle_pct':75},'test','now')
 assert owner(d,'now') and not owner(d,'again')
 assert d['fixed']=={**F,**OWNER} and d['adjustable']['haggle_pct']==75 and len(d['history'])==2
 assert run({'op':'other'},kit)['error']=='invalid_op'