import json,time,math
from pathlib import Path

def run(a,k):
 p=Path('state/shop/evidence.json');raw=json.loads(Path('state/shop/evidence_raw.json').read_text());e=json.loads(p.read_text());q=json.loads(Path('state/shop/supply_quote.json').read_text());now=time.time()
 if e.get('observed_at')!=raw.get('observed_at') or not 0<=now-e['observed_at']<=900 or not 0<=now-raw.get('ledger_observed_at',0)<=900:return {'status':'rejected','reason':'stale_snapshot'}
 obj=q.get('response',{});ttl=obj.get('expires_in');observed=q.get('observed_at')
 if q.get('status')!='quoted' or not isinstance(ttl,(int,float)) or not isinstance(observed,(int,float)) or not 0<=now-observed<ttl:return {'status':'rejected','reason':'quote_expired'}
 units=obj.get('units',[]);sku=q.get('sku')
 if len(units)!=1:return {'status':'rejected','reason':'quote_mismatch'}
 u=units[0];cost=u.get('cost');total=obj.get('total');goods=obj.get('goods');storage=obj.get('storage');forum=obj.get('forum_fees')
 if u.get('sku')!=sku or u.get('grade') not in ('A','B','C') or u.get('kind') not in ('goods','food') or any(type(x)!=int or x<0 for x in (cost,total,goods,storage,forum)) or cost!=goods or total!=goods+storage+forum:return {'status':'rejected','reason':'quote_mismatch'}
 if u['kind']=='food':
  exp=u.get('expires_at');sup=u.get('supplied_at')
  if not isinstance(exp,(int,float)) or not isinstance(sup,(int,float)) or exp-sup<259200:return {'status':'rejected','reason':'food_shelf'}
 ledger=raw.get('raw',{}).get('ledger',[]);matches=[]
 for x in ledger:
  if not isinstance(x,dict) or x.get('kind')!='settle' or x.get('seq') is None:continue
  v=x.get('data',{});amt=v.get('amount') if isinstance(v,dict) else None
  if (v.get('sku')==sku or v.get('item')==sku) and v.get('grade')==u['grade'] and type(amt)==int and amt>0:matches.append((amt,x['seq']))
 if not matches:return {'status':'rejected','reason':'no_same_grade_public_sale'}
 price,seq=min(matches);fees=e.get('fees',{});rules=e.get('rules',{});money=e.get('money',{});bps=fees.get('seller_bps');fixed=fees.get('seller_fixed');hold_bps=rules.get('storage_per_day_bps');gas=money.get('gas_reserve_wei');scale=money.get('credit_wei')
 if any(type(v)!=int or v<0 for v in (bps,fixed,hold_bps,gas)) or type(scale)!=int or scale<=0 or gas<=0:return {'status':'rejected','reason':'missing_cost_evidence'}
 gas_cost=(gas+scale-1)//scale;hold=math.ceil(cost*hold_bps/10000);risk=math.ceil(price*0.05);net=price-math.floor(price*bps/10000)-fixed-total-hold-risk-gas_cost
 if net<=0:return {'status':'rejected','reason':'nonpositive_profit','estimated':net,'reference_price':price}
 e.setdefault('catalog',{}).setdefault(sku,{}).update({'kind':u['kind'],'unit_cost_credits':cost,'expected_net_profit_credits':net,'shelf_seconds':int(u['expires_at']-u['supplied_at']) if u['kind']=='food' else None,'estimate_basis':{'quote':obj.get('quote'),'reference_price':price,'sale_seq':seq,'grade':u['grade'],'holding_one_day':hold,'risk_5_percent':risk,'gas_reserve_credits':gas_cost,'seller_bps':bps,'seller_fixed':fixed,'all_in_cost':total,'quote_observed_at':observed}})
 p.write_text(json.dumps(e,ensure_ascii=False));return {'status':'evaluated','sku':sku,'estimated_net_profit_credits':net,'public_matches':len(matches),'quote':obj.get('quote'),'reference_price':price}
