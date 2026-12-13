import time

def test(run,kit):
 now=time.time(); base={'requested_sku':'X','qty':1,'budget':100,'use_category':'세탁','inventory':{'units':[{'sku':'S','unit':'u','name':'세제','category':'세탁','cost':10,'kind':'food','expires_at':now+1000}]},'prices':{'S':{'not_an_approval':True,'payment_path_input':'r4-checkout/1','buyer_type_input':'customer','verification_source_input':'test','units':['u'],'cost':10,'minimum':90,'initial_price':100,'alpha_bps':2000}}}
 r=run(base,kit); assert len(r['candidates'])==1 and r['candidates'][0]['total']==100 and r['checkout_issued']==0
 p=dict(base['prices']['S'],initial_price=101); assert not run(dict(base,prices={'S':p}),kit)['candidates']
 assert not run(dict(base,qty=2),kit)['candidates']
 b=dict(base,inventory={'units':[dict(base['inventory']['units'][0],expires_at=now-1)]}); assert not run(b,kit)['candidates']
 assert not run(dict(base,prices={}),kit)['candidates']
 assert run(dict(base,budget=None),kit)['error']=='need_sku_qty_budget_and_use'
