def test(run,kit):
 import json,time
 from pathlib import Path
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);n=int(time.time());(p/'evidence.json').write_text(json.dumps({'observed_at':n,'fees':{'seller_bps':100,'seller_fixed':210},'rules':{'storage_per_day_bps':1200}}));(p/'evidence_raw.json').write_text(json.dumps({'observed_at':n,'ledger_observed_at':n,'raw':{'ledger':[{'seq':7,'kind':'settle','data':{'sku':'s'}}]}}));(p/'supply_quote.json').write_text(json.dumps({'status':'quoted','observed_at':n,'sku':'s','response':{'quote':'q','expires_in':120,'goods':1000,'storage':0,'forum_fees':0,'total':1000,'units':[{'sku':'s','grade':'B','kind':'goods','cost':1000,'list_price':3000}]}}));r=run({},kit);assert r['status']=='evaluated' and r['estimated_net_profit_credits']==1490
