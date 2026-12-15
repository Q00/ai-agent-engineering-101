def test(run,kit):
 import json,os,hashlib
 e=run.__globals__['evaluate']; now=500000; opts={'asks_min':20,'trial_sales_min':2,'trial_idle_hours':48}
 stock={'items':[{'sku':'G12345678','kind':'시험','status':'active','added_at':1}],'never_buy':[]};policy={'adjustable':{'display_min_retail':100000}}
 sales=[{'sku':'G12345678','at':2,'order':'o-1'},{'sku':'G12345678','at':3,'order':'o-2'}]
 a,b,v=e(stock,policy,{},sales,[],[],now,opts);assert len(a)==1 and a[0]['tier']=='request' and a[0]['change']['after']=='정식'
 a,b,v=e(stock,policy,{},[],[{'sku':'G12345678','state':'stocked','at':2,'units':['u1']}],[],now,opts);assert not a and any('보류' in x for x in b)
 demand={'items':[{'word':'밥솥','no_stock':55,'catalog':[{'sku':'G82f7c287','list_price':42300}]}]};a,b,v=e(stock,policy,demand,[],[],[],now,opts);assert not a and any('미만' in x for x in b)
 p={'id':'m-old','status':'pending',**e(stock,policy,{},sales,[],[],now,opts)[0][0]};a,b,v=e(stock,policy,{},sales,[],[p],now,opts);assert not a
 paths=['data/tables/stock.json','data/tables/promo.json','data/meta/proposals.jsonl','data/meta/changes.jsonl']
 def digest(p):return hashlib.sha256(open(p,'rb').read()).hexdigest() if os.path.exists(p) else None
 before=[digest(p) for p in paths];run({'op':'review','dry_run':True},kit);assert before==[digest(p) for p in paths]