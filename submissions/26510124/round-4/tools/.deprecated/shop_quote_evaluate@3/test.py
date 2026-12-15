def test(run,kit):
 import json,time
 from pathlib import Path
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);n=int(time.time());e={'observed_at':n,'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200},'money':{'credit_wei':1000,'gas_reserve_wei':100000}};raw={'observed_at':n,'ledger_observed_at':n,'raw':{'ledger':[{'seq':7,'kind':'settle','data':{'sku':'s','grade':'B','amount':3000}},{'seq':8,'kind':'settle','data':{'sku':'s','grade':'A','amount':1000}}]}};q={'status':'quoted','observed_at':n,'sku':'s','response':{'quote':'q','expires_in':120,'goods':1000,'storage':0,'forum_fees':0,'total':1000,'units':[{'sku':'s','grade':'B','kind':'goods','cost':1000,'list_price':9999}]}}
 for name,value in [('evidence.json',e),('evidence_raw.json',raw),('supply_quote.json',q)]: (p/name).write_text(json.dumps(value))
 r=run({},kit);assert r['status']=='evaluated' and r['reference_price']==3000 and r['estimated_net_profit_credits']==1390
 raw['raw']['ledger'][0]['data']['grade']='C';(p/'evidence_raw.json').write_text(json.dumps(raw));assert run({},kit)['reason']=='no_same_grade_public_sale'
 q['observed_at']=n-121;(p/'supply_quote.json').write_text(json.dumps(q));assert run({},kit)['reason']=='quote_expired'
