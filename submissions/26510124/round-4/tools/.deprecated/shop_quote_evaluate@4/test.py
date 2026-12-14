import json,time
from pathlib import Path
def test(run,kit):
 def U(r):
  if isinstance(r,dict) and 'status' not in r and isinstance(r.get('result'),dict):return r['result']
  return r
 def case(target=None,unit=None,ledger=None,catalog=None,qage=5,ttl=300):
  now=time.time();t=now-5
  tg={'sku':'SKU1','qty':1,'min_grade':'B','max_total_credits':150,'direct_request_count':2,'pricing':{'expected_sale_price':200,'basis':'two direct inquiries quoting 200'}}
  tg.update(target or {})
  u={'sku':'SKU1','grade':'A','kind':'goods','cost':100};u.update(unit or {})
  q={'status':'quoted','sku':'SKU1','observed_at':now-qage,'response':{'quote':'Q-1','expires_in':ttl,'units':[u],'total':100,'goods':100,'storage':0,'forum_fees':0}}
  if ledger is None:ledger=[{'kind':'settle','seq':3,'data':{'sku':'SKU1','grade':'B','amount':500}},{'kind':'quote','seq':4,'data':{'sku':'SKU1','grade':'A','amount':999}},{'kind':'settle','seq':5,'data':{'sku':'OTHER','grade':'A','amount':400}}]
  raw={'observed_at':t,'ledger_observed_at':t,'raw':{'ledger':ledger,'catalog':catalog if catalog is not None else [{'sku':'SKU1','list_price':220},{'sku':'OTHER','list_price':900}]}}
  ev={'observed_at':t,'fees':{'seller_bps':500,'seller_fixed':2},'rules':{'storage_per_day_bps':100},'money':{'gas_reserve_wei':10**15,'credit_wei':10**15},'notes':'keep'}
  s=Path('state/shop');s.mkdir(parents=True,exist_ok=True)
  (s/'supply_quote.json').write_text(json.dumps(q));(s/'evidence_raw.json').write_text(json.dumps(raw));(s/'evidence.json').write_text(json.dumps(ev))
  rb=(s/'evidence_raw.json').read_text();qb=(s/'supply_quote.json').read_text()
  r=U(run({'_shop_policy':{'analyst_plan':{'plan_id':'PLAN-T','targets':[tg]}}},kit))
  after=json.loads((s/'evidence.json').read_text())
  assert (s/'evidence_raw.json').read_text()==rb and (s/'supply_quote.json').read_text()==qb,'raw ledger/quote must be untouched'
  return r,after,ev,q
 def rej(res,reason):
  r,after,ev,q=res
  assert isinstance(r,dict) and r.get('status')=='rejected' and r.get('reason')==reason,(reason,r)
  assert after==ev,'rejection must not write'
 r,after,ev,q=case()
 assert r['status']=='evaluated' and r['source']=='repeated_direct_demand' and r['sale_seq'] is None and r['reference_price']==200 and r['estimated_net_profit_credits']==76 and r['public_matches']==0 and r['confirmed_sale'] is False,r
 c=after['catalog']['SKU1'];b=c['estimate_basis']
 assert b['source']=='repeated_direct_demand' and b['direct_request_count']==2 and b['plan_id']=='PLAN-T' and b['quote']=='Q-1' and b['quote_observed_at']==q['observed_at'] and b['sale_seq'] is None and b['confirmed_sale'] is False and b['catalog_list_price']==220,b
 assert c['expected_net_profit_credits']==76 and c['unit_cost_credits']==100 and c['kind']=='goods' and c['shelf_seconds'] is None
 assert {x:y for x,y in after.items() if x!='catalog'}==ev
 r,after,ev,q=case(target={'pricing':{'expected_sale_price':200,'basis':'direct'}},catalog=[{'sku':'SKU1','list_price':150}])
 assert r['status']=='evaluated' and r['reference_price']==150 and r['estimated_net_profit_credits']==30,r
 rej(case(target={'direct_request_count':1}),'no_same_grade_public_sale')
 rej(case(target={'direct_request_count':0,'forum_request_count':9,'forum_mentions':['t1','t2','t3']}),'no_same_grade_public_sale')
 rej(case(target={'qty':2}),'no_same_grade_public_sale')
 rej(case(target={'pricing':{'expected_sale_price':200,'basis':''}}),'no_same_grade_public_sale')
 rej(case(target={'pricing':{'basis':'x'}}),'no_same_grade_public_sale')
 r,after,ev,q=case(target={'pricing':{'expected_sale_price':250,'basis':'est'}},ledger=[{'kind':'settle','seq':7,'data':{'sku':'SKU1','grade':'A','amount':180}},{'kind':'settle','seq':8,'data':{'sku':'SKU1','grade':'A','amount':300}}])
 assert r['status']=='evaluated' and r['source']=='public_sale' and r['sale_seq']==7 and r['reference_price']==180 and r['estimated_net_profit_credits']==58 and r['public_matches']==2,r
 b=after['catalog']['SKU1']['estimate_basis'];assert b['source']=='public_sale' and b['sale_seq']==7 and b['actual_sale_price']==180
 rej(case(target={'max_total_credits':99}),'over_max_total')
 rej(case(unit={'grade':None},target={'direct_request_count':5}),'quote_mismatch')
 rej(case(unit={'grade':'C'}),'grade_below_minimum')
 rej(case(qage=100,ttl=60),'quote_expired')
 rej(case(target={'pricing':{'expected_sale_price':110,'basis':'low'}}),'nonpositive_profit')
 rej(case(target={'pricing':{'expected_sale_price':120,'basis':'thin'}}),'insufficient_profit')
 return True
