import json,time,math
from pathlib import Path

def run(a,k):
 p=Path('state/shop/evidence.json');raw=json.loads(Path('state/shop/evidence_raw.json').read_text());e=json.loads(p.read_text());q=json.loads(Path('state/shop/supply_quote.json').read_text());now=int(time.time())
 if e['observed_at']!=raw['observed_at'] or now-e['observed_at']>900 or now-raw.get('ledger_observed_at',0)>900:return {'status':'rejected','reason':'stale_snapshot'}
 if q.get('status')!='quoted' or not 0<=now-q['observed_at']<q['response']['expires_in']:return {'status':'rejected','reason':'quote_expired'}
 obj=q['response'];u=obj['units'][0];sku=q['sku'];cost=u['cost'];price=u['list_price'];fees=e['fees'];rules=e['rules']
 if len(obj['units'])!=1 or u['sku']!=sku or u['grade'] not in ('A','B','C') or type(cost)!=int or cost!=obj['goods'] or obj['total']!=obj['goods']+obj['storage']+obj['forum_fees']:return {'status':'rejected','reason':'quote_mismatch'}
 ledger=raw.get('raw',{}).get('ledger',[]);matches=[]
 for x in ledger:
  if not isinstance(x,dict) or x.get('kind')!='settle' or x.get('seq') is None:continue
  v=x.get('data') if isinstance(x.get('data'),dict) else x
  if v.get('sku')==sku or v.get('item')==sku:matches.append(x)
 if not matches:return {'status':'rejected','reason':'no_public_sale'}
 if u.get('kind')=='food' and (type(u.get('expires_at'))!=int or u['expires_at']-u['supplied_at']<259200):return {'status':'rejected','reason':'food_shelf'}
 bps=fees['seller_bps'];fixed=fees['seller_fixed'];hold=math.ceil(cost*rules['storage_per_day_bps']/10000);risk=math.ceil(price*0.05);net=price-math.floor(price*bps/10000)-fixed-obj['total']-hold-risk
 if net<=0:return {'status':'rejected','reason':'nonpositive_profit','estimated':net}
 e.setdefault('catalog',{}).setdefault(sku,{}).update({'kind':u['kind'],'unit_cost_credits':cost,'expected_net_profit_credits':net,'shelf_seconds':u.get('expires_at',0)-u.get('supplied_at',0) if u['kind']=='food' else None,'estimate_basis':{'quote':obj['quote'],'reference_price':price,'holding_one_day':hold,'risk_5_percent':risk,'seller_bps':bps,'seller_fixed':fixed,'all_in_cost':obj['total'],'quote_observed_at':q['observed_at']}})
 p.write_text(json.dumps(e,ensure_ascii=False));return {'status':'evaluated','sku':sku,'estimated_net_profit_credits':net,'public_matches':len(matches),'quote':obj['quote']}
