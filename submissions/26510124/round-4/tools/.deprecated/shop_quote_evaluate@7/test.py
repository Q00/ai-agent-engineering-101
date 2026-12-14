import json,time,math
from pathlib import Path
def test(run,kit):
 def U(r):
  if isinstance(r,dict) and 'status' not in r and isinstance(r.get('result'),dict):return r['result']
  return r
 def TP(**kw):
  d={'profile':'turnover-v1','gas_credits':1,'seller_bps':500,'seller_fixed':2,'storage_bps':100};d.update(kw);return d
 def case(target=None,unit=None,ledger=None,catalog=None,qage=5,ttl=300,ep=None,money=None,eage=5,lage=5,rs=None,rra=1):
  now=time.time();t=now-eage
  tg={'sku':'SKU1','qty':1,'min_grade':'B','max_total_credits':150,'direct_request_count':2,'pricing':{'expected_sale_price':200,'basis':'two direct inquiries quoting 200'}}
  tg.update(target or {})
  u={'sku':'SKU1','grade':'A','kind':'goods','cost':100};u.update(unit or {})
  q={'status':'quoted','sku':'SKU1','observed_at':now-qage,'response':{'quote':'Q-1','expires_in':ttl,'units':[u],'total':100,'goods':100,'storage':0,'forum_fees':0}}
  if ledger is None:ledger=[{'kind':'settle','seq':3,'data':{'sku':'SKU1','grade':'B','amount':500}},{'kind':'quote','seq':4,'data':{'sku':'SKU1','grade':'A','amount':999}},{'kind':'settle','seq':5,'data':{'sku':'OTHER','grade':'A','amount':400}}]
  raw={'observed_at':t,'ledger_observed_at':now-lage,'raw':{'ledger':ledger,'catalog':catalog if catalog is not None else [{'sku':'SKU1','list_price':220},{'sku':'OTHER','list_price':900}]}}
  if rs is not None:raw['raw']['restock']=rs
  if rs is not None and rra is not None:raw['restock_received_at']=t+rra
  ev={'observed_at':t,'fees':{'seller_bps':500,'seller_fixed':2},'rules':{'storage_per_day_bps':100},'money':money if money is not None else {'gas_reserve_wei':10**15,'credit_wei':10**15},'notes':'keep'}
  s=Path('state/shop');s.mkdir(parents=True,exist_ok=True)
  (s/'supply_quote.json').write_text(json.dumps(q));(s/'evidence_raw.json').write_text(json.dumps(raw));(s/'evidence.json').write_text(json.dumps(ev))
  rb=(s/'evidence_raw.json').read_text();qb=(s/'supply_quote.json').read_text()
  pol={'analyst_plan':{'plan_id':'PLAN-T','targets':[tg]}}
  if ep is not None:pol['execution_pricing']=ep
  r=U(run({'_shop_policy':pol},kit))
  after=json.loads((s/'evidence.json').read_text())
  assert (s/'evidence_raw.json').read_text()==rb and (s/'supply_quote.json').read_text()==qb,'raw ledger/quote must be untouched'
  return r,after,ev,q
 def rej(res,reason):
  r,after,ev,q=res
  assert isinstance(r,dict) and r.get('status')=='rejected' and r.get('reason')==reason,(reason,r)
  assert after==ev,'rejection must not write'
 def ok(res,net,ref,src):
  r,after,ev,q=res
  assert isinstance(r,dict) and r.get('status')=='evaluated' and r['estimated_net_profit_credits']==net and r['reference_price']==ref and r['source']==src,(net,ref,src,r)
  assert {x:y for x,y in after.items() if x!='catalog'}==ev,'money/fees/rules must be untouched'
  c=after['catalog']['SKU1'];b=c['estimate_basis']
  assert c['expected_net_profit_credits']==net and c['unit_cost_credits']==100 and b['reference_price']==ref and b['plan_id']=='PLAN-T' and b['quote']=='Q-1' and b['quote_observed_at']==q['observed_at'] and b['all_in_cost']==100 and b['holding_one_day']==1 and b['grade']=='A',b
  return r,b
 r,after,ev,q=case()
 assert r['status']=='evaluated' and r['source']=='repeated_direct_demand' and r['sale_seq'] is None and r['reference_price']==200 and r['estimated_net_profit_credits']==76 and r['public_matches']==0 and r['confirmed_sale'] is False,r
 c=after['catalog']['SKU1'];b=c['estimate_basis']
 assert b['source']=='repeated_direct_demand' and b['direct_request_count']==2 and b['plan_id']=='PLAN-T' and b['quote']=='Q-1' and b['quote_observed_at']==q['observed_at'] and b['sale_seq'] is None and b['confirmed_sale'] is False and b['catalog_list_price']==220,b
 assert 'pricing_profile' not in b and 'pricing_profile' not in r and 'sale_reference' not in b and b['risk_5_percent']==10 and b['gas_reserve_credits']==1 and b['seller_fee']==10,b
 assert c['expected_net_profit_credits']==76 and c['unit_cost_credits']==100 and c['kind']=='goods' and c['shelf_seconds'] is None
 assert {x:y for x,y in after.items() if x!='catalog'}==ev
 r,after,ev,q=case(target={'pricing':{'expected_sale_price':200,'basis':'direct'}},catalog=[{'sku':'SKU1','list_price':150}])
 assert r['status']=='evaluated' and r['reference_price']==150 and r['estimated_net_profit_credits']==30,r
 rej(case(target={'direct_request_count':1}),'no_same_grade_public_sale')
 rej(case(target={'direct_request_count':0,'forum_request_count':9,'forum_mentions':['t1','t2','t3']}),'no_same_grade_public_sale')
 rej(case(target={'qty':2}),'no_same_grade_public_sale')
 rej(case(target={'pricing':{'expected_sale_price':200,'basis':''}}),'no_same_grade_public_sale')
 rej(case(target={'pricing':{'basis':'x'}}),'no_same_grade_public_sale')
 PL=[{'kind':'settle','seq':7,'data':{'sku':'SKU1','grade':'A','amount':180}},{'kind':'settle','seq':8,'data':{'sku':'SKU1','grade':'A','amount':300}}]
 r,after,ev,q=case(target={'pricing':{'expected_sale_price':250,'basis':'est'}},ledger=PL)
 assert r['status']=='evaluated' and r['source']=='public_sale' and r['sale_seq']==7 and r['reference_price']==180 and r['estimated_net_profit_credits']==58 and r['public_matches']==2,r
 b=after['catalog']['SKU1']['estimate_basis'];assert b['source']=='public_sale' and b['sale_seq']==7 and b['actual_sale_price']==180 and 'pricing_profile' not in b
 rej(case(target={'max_total_credits':99}),'over_max_total')
 rej(case(unit={'grade':None},target={'direct_request_count':5}),'quote_mismatch')
 rej(case(unit={'grade':'Z'}),'quote_mismatch')
 rej(case(unit={'grade':'C'}),'grade_below_minimum')
 rej(case(qage=100,ttl=60),'quote_expired')
 rej(case(eage=1000),'stale_snapshot')
 rej(case(lage=1000),'stale_snapshot')
 rej(case(target={'pricing':{'expected_sale_price':110,'basis':'low'}}),'nonpositive_profit')
 rej(case(target={'pricing':{'expected_sale_price':120,'basis':'thin'}}),'insufficient_profit')
 r,b=ok(case(ep={'gas_credits':1}),76,200,'repeated_direct_demand');assert 'pricing_profile' not in b and b['risk_5_percent']==10
 SL={'pricing':{'expected_sale_price':120,'basis':'thin'}}
 r,b=ok(case(target=SL,ep=TP()),10,120,'repeated_direct_demand')
 assert r.get('pricing_profile')=='turnover-v1' and r['confirmed_sale'] is False and r['sale_seq'] is None,r
 assert b['pricing_profile']=='turnover-v1' and b['risk_5_percent']==0 and b['gas_reserve_credits']==1 and b['seller_fee']==6 and b['seller_fixed']==2 and b['seller_bps']==500 and b['plan_expected_sale_price']==120 and b['confirmed_sale'] is False and b['direct_request_count']==2 and b['catalog_list_price']==220 and b['sale_seq'] is None and b['qty']==1,b
 rej(case(target=SL),'insufficient_profit')
 r,b=ok(case(ep=TP()),86,200,'repeated_direct_demand');assert b['risk_5_percent']==0 and b['pricing_profile']=='turnover-v1' and 'sale_reference' not in b
 r,b=ok(case(ep=TP(sale_reference=None)),86,200,'repeated_direct_demand');assert 'sale_reference' not in b and 'sale_seqs' not in r
 r,b=ok(case(target={'pricing':{'expected_sale_price':250,'basis':'est'}},ledger=PL,ep=TP()),67,180,'public_sale')
 assert r['sale_seq']==7 and r['public_matches']==2 and b['actual_sale_price']==180 and b['sale_seq']==7 and b['pricing_profile']=='turnover-v1' and b['risk_5_percent']==0,b
 M={'gas_reserve_wei':5*10**15+1,'credit_wei':10**15};gmax=-(-M['gas_reserve_wei']//M['credit_wei']);assert gmax==6
 r,b=ok(case(money=M),71,200,'repeated_direct_demand');assert b['gas_reserve_credits']==6 and 'pricing_profile' not in b
 r,b=ok(case(money=M,ep=TP(gas_credits=6)),81,200,'repeated_direct_demand');assert b['gas_reserve_credits']==6
 r,b=ok(case(money=M,ep=TP(gas_credits=3)),84,200,'repeated_direct_demand');assert b['gas_reserve_credits']==3
 rej(case(money=M,ep=TP(gas_credits=7)),'invalid_pricing_profile')
 res=case(target={'pricing':{'expected_sale_price':108,'basis':'loss'}},ep=TP());rej(res,'nonpositive_profit');assert res[0]['estimated']==-2,res[0]
 rej(case(target={'pricing':{'expected_sale_price':110,'basis':'zero'}},ep=TP()),'nonpositive_profit')
 res=case(target={'pricing':{'expected_sale_price':111,'basis':'thin'}},ep=TP());rej(res,'insufficient_profit');assert res[0]['estimated']==1 and res[0]['required_min']==math.ceil(111/100),res[0]
 rej(case(target={'pricing':{'expected_sale_price':111,'basis':'thin'}}),'nonpositive_profit')
 for bad in (TP(profile='turnover-v2'),TP(profile='TURNOVER-V1'),TP(seller_bps=400),TP(seller_bps='500'),TP(seller_fixed=3),TP(storage_bps=50),TP(storage_bps=None),TP(gas_credits=0),TP(gas_credits=-1),TP(gas_credits=2),TP(gas_credits=True),TP(gas_credits=1.0),{x:y for x,y in TP().items() if x!='seller_fixed'},{x:y for x,y in TP().items() if x!='gas_credits'},'turnover-v1',['turnover-v1']):
  rej(case(target=SL,ep=bad),'invalid_pricing_profile')
 T=TP()
 rej(case(target={'direct_request_count':1},ep=T),'no_same_grade_public_sale')
 rej(case(target={'direct_request_count':0,'forum_request_count':9,'forum_mentions':['t1','t2','t3']},ep=T),'no_same_grade_public_sale')
 rej(case(target={'qty':2},ep=T),'no_same_grade_public_sale')
 rej(case(target={'max_total_credits':99},ep=T),'over_max_total')
 rej(case(unit={'grade':'Z'},ep=T),'quote_mismatch')
 rej(case(unit={'grade':None},target={'direct_request_count':5},ep=T),'quote_mismatch')
 rej(case(unit={'grade':'C'},ep=T),'grade_below_minimum')
 rej(case(qage=100,ttl=60,ep=T),'quote_expired')
 rej(case(eage=1000,ep=T),'stale_snapshot')
 rej(case(lage=1000,ep=T),'stale_snapshot')
 CK={'now':1e6,'round':4};RT={'pricing':{'expected_sale_price':900,'basis':'b'}};BC=[{'sku':'SKU1','list_price':1000}];RV=TP(sale_reference='recent-v1')
 def L(*rows):return [{'kind':'settle','seq':s[0],'ts':1e6-s[3],'data':{'sku':'SKU1','grade':(list(s)+['A'])[4],'amount':s[1],'shop':s[2]}} for s in rows]
 def RC(rows,target=RT,catalog=BC,ep=RV,rs=CK,rra=1,extra=()):return case(target=target,ledger=L(*rows)+list(extra),catalog=catalog,ep=ep,rs=rs,rra=rra)
 def rok(res,ref,seq,seqs,src='recent_public_sales'):
  r,b=ok(res,ref-(ref*500+9999)//10000-104,ref,src)
  assert r['sale_seq']==seq==b['sale_seq'] and r['sale_seqs']==seqs==b['sale_seqs'] and b['sale_reference']==r['sale_reference']=='recent-v1' and b['pricing_profile']=='turnover-v1' and b['risk_5_percent']==0 and abs(b['market_reference_at']-1e6-4)<5 and r['confirmed_sale'] is False,(r,b)
  if src=='recent_public_sales':assert b['actual_sale_price']>=ref and b['estimated_revenue'] is True and b['confirmed_sale'] is False and r['public_matches']==len(seqs),b
  return r,b
 for rows,ref,seq,seqs in (([(1,300,'s1',100),(2,400,'s2',200),(3,500,'s1',300),(4,10,'s3',180000)],400,2,[1,2,3]),([(1,600,'a',10),(2,300,'b',20),(3,500,'a',30),(4,400,'b',40)],400,4,[1,2,3,4]),([(1,300,'a',10),(2,400,'a',20),(3,500,'a',30)],300,1,[1,2,3]),([(1,500,'a',10),(2,350,'b',20)],350,2,[1,2]),([(1,400,'a',10),(2,410,'b',20),(3,420,'a',30),(4,430,'b',40),(5,440,'a',50),(6,10,'c',60),(7,20,'c',70),(8,990,'c',80)],420,3,[1,2,3,4,5]),([(1,500,'a',10),(1,500,'a',10),(2,300,'b',20)],300,2,[1,2]),([(1,100,'a',10,'B'),(2,120,'b',-500),(3,400,'a',20),(4,450,'b',30),(5,90,'c',1e6-time.time())],400,3,[3,4]),([(1,300,'a',21590),(2,200,'b',21610)],300,1,[1])):
  rok(RC(rows),ref,seq,seqs)
 rej(RC([(1,500,'a',10),(1,400,'a',10),(2,300,'b',20)]),'conflicting_sale_seq')
 for rs,rra in ((None,1),({'now':1e6,'round':3},1),({'now':0,'round':4},1),({'now':'1e6','round':4},1),({'now':float('inf'),'round':4},1),({'round':4},1),(CK,None),(CK,-1),(CK,10)):
  rej(RC([(1,500,'a',10),(2,400,'b',20)],rs=rs,rra=rra),'invalid_market_clock')
 rok(RC([(1,50,'a',180000),(2,60,'b',10,'C')],target={},catalog=None,extra=[{'kind':'settle','seq':9,'data':{'sku':'SKU1','grade':'A','amount':40,'shop':'z'}}]),200,None,[],'repeated_direct_demand')
 rej(RC([(1,50,'a',180000)],target={'direct_request_count':1},catalog=None),'no_same_grade_public_sale')
 rok(RC([(1,500,'a',10),(2,600,'b',20)],target={'pricing':{'expected_sale_price':300,'basis':'b'}}),300,1,[1,2])
 rok(RC([(1,500,'a',10),(2,600,'b',20)],catalog=[{'sku':'SKU1','list_price':250}]),250,1,[1,2])
 rej(RC([(1,500,'a',10),(2,600,'b',20)],catalog=[]),'missing_catalog_list_price')
 res=RC([(1,105,'a',10),(2,106,'b',20)]);rej(res,'nonpositive_profit');assert res[0]['estimated']==-5,res[0]
 for bad in (TP(sale_reference='recent-v2'),TP(sale_reference=1),{'sale_reference':'recent-v1'}):
  rej(RC([(1,500,'a',10)],ep=bad),'invalid_pricing_profile')
 return True
