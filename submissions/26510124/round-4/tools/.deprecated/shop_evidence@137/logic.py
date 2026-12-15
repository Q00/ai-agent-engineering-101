import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x,p=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if p else x>=0) else None
def S(x,keys,p=False):
 if isinstance(x,dict):
  for k in keys:
   v=N(x.get(k),p)
   if v is not None:return v
  for v in x.values():
   z=S(v,keys,p)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=S(v,keys,p)
   if z is not None:return z
 return None

def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {};r=httpx.get(kit.market+p,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};err.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=raw.get('chain');iv=raw.get('inventory');allr=list(raw.values())
 cw=S(ch,('credit_wei',),True);bal=S(iv,('balance','balance_credits'));money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':S(allr,('gas_reserve_wei','gas_reserve')),'pending_outgoing_wei':S(allr,('pending_outgoing_wei','pending_wei'))}
 fees={'seller_bps':S(ch,('market_fee_bps','seller_bps')),'seller_fixed':S(ch,('network_fee_credits','seller_fixed')),'buyer_bps':S(allr,('buyer_bps','buyer_fee_bps')),'buyer_fixed':S(allr,('buyer_fixed','buyer_fee_credits'))}
 for g,n in ((money,'money'),(fees,'fees')):
  for k,v in g.items():
   if v is None:err.append(n+'.'+k+' unavailable')
 c=raw.get('catalog');rows=L(c) if isinstance(c,list) else L(D(c).get('items'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in L(D(iv).get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   q=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':S(x,('storage_cost',)),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':q.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(D(iv).get('units'),list):err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':S(allr,('storage_per_day_bps','storage_bps')),'goods_hold_seconds':S(allr,('goods_hold_seconds','hold_seconds'),True)};due={'storage_due_credits':S(allr,('storage_due_credits','storage_due','due_storage_credits')),'forum_due_credits':S(allr,('forum_due_credits','forum_due','due_forum_credits'))};launch={'capital_credits':S(allr,('capital_credits','initial_capital_credits')),'acquired_units':S(allr,('acquired_units','lifetime_acquired_units')),'spent_credits':S(allr,('spent_credits','lifetime_spent_credits'))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None:err.append(k+' unavailable')
 rs=raw.get('restock');nxt=S(rs,('next_supply_at',),True) or (rs.get('opens_at') if isinstance(rs,dict) and isinstance(rs.get('opens_at'),int) and rs['opens_at']>now else None)
 if nxt is None:err.append('next_supply_at unavailable or not future')
 try:old=json.loads((root/'evidence.json').read_text())
 except Exception:old={}
 d=raw.get('demand');sig=L(d) if isinstance(d,list) else L(D(d).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch};t=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(t,encoding='utf-8');(root/'observed.json').write_text(t,encoding='utf-8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
