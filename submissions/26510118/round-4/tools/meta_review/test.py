from logic import evaluate,apply_change,ts
import copy

def test(run,kit):
 now=1800000000;start=now-200000;opts={'asks_min':20,'trial_sales_min':2,'trial_idle_hours':48}
 stock={'items':[{'sku':'G12345678','kind':'시험','status':'active','added_at':start},{'sku':'G87654321','kind':'시험','status':'active','added_at':start}],'never_buy':[]};policy={'adjustable':{'display_min_retail':100000}}
 demand={'items':[{'word':'밥솥','no_stock':30,'catalog':[{'sku':'G11111111','list_price':42300}]},{'our_sku':'G87654321','asks':10,'no_stock':0,'catalog':[]}]}
 sales=[{'sku':'G12345678','order':'o1','at':start+1},{'sku':'G12345678','order':'o2','at':start+2}];supply=[{'state':'stocked','sku':'G87654321','at':start+1,'units':['u1']}];inv={'authoritative':True,'at':now,'units':[{'sku':'G87654321','unit':'u1'}]}
 out,blocked,v,s,p=evaluate(stock,policy,demand,sales,supply,[],[],inv,now,opts,{'focus':[]})
 assert len(out)==3 and any(x['tier']=='request' and x['change']['field']=='kind' for x in out)
 assert any(x['tier']=='self' and x['change']['after']=='paused' for x in out) and s['items'][1]['status']=='paused'
 assert any(x['table']=='promo' for x in out) and any('바닥' in x for x in blocked)
 out2,_,_,_,_=evaluate(stock,policy,demand,sales,supply,out,[],inv,now,opts,{'focus':[]});assert not out2
 assert ts('2026-12-07')==1796569200
 base=copy.deepcopy(stock);req=out[0];apply_change(base,{},req);assert base['items'][0]['kind']=='정식'
 assert run({'op':'review','dry_run':True},kit).get('dry_run') is True
 assert not run({'op':'apply','id':'missing','dry_run':True},kit)['ok']