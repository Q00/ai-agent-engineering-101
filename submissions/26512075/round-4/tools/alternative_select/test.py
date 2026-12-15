import copy,time

def test(run,kit):
 base={'requested_sku':'X','qty':1,'budget':1335,'use_category':'세탁','inventory':{'units':[{'sku':'S','unit':'u','name':'세제','category':'세탁','cost':1000,'kind':'food','expires_at':time.time()+3600}]},'prices':{'S':{'not_an_approval':True,'pricing_basis':'selected_units_actual_cost','payment_path_input':'r4-checkout/1','buyer_type_input':'customer','verification_source_input':'synthetic test only','units':['u'],'cost':1000,'minimum':1333,'initial_price':1335,'alpha_bps':3350}}}
 r=run(base,kit)
 assert len(r['candidates'])==1 and r['candidates'][0]['total']==1335 and r['checkout_issued']==0
 assert not run(dict(base,budget=1334),kit)['candidates']
 assert not run(dict(base,qty=2),kit)['candidates']
 for changes in ({'expires_at':0},{'status':'sold'},{'cost':0},{'cost':None},{'sku':'OTHER'},{'category':'다른용도'}):
  b=copy.deepcopy(base); b['inventory']['units'][0].update(changes)
  x=run(b,kit); assert not x['candidates'] and x['checkout_issued']==0
 assert not run(dict(base,inventory={'units':[]}),kit)['candidates']
 assert not run(dict(base,prices={}),kit)['candidates']
 for changes in ({'minimum':1335},{'initial_price':1333},{'cost':999},{'units':['wrong']},{'pricing_basis':'list_price'},{'verification_source_input':''},{'payment_path_input':'unknown'}):
  b=copy.deepcopy(base); b['prices']['S'].update(changes)
  assert not run(b,kit)['candidates']
 b=copy.deepcopy(base)
 for s in ('T','U'):
  b['inventory']['units'].append(dict(b['inventory']['units'][0],sku=s,unit=s))
  b['prices'][s]=dict(b['prices']['S'],units=[s])
 assert len(run(b,kit)['candidates'])==2
 assert run(dict(base,budget=None),kit)['error']=='need_sku_qty_budget_and_use'
