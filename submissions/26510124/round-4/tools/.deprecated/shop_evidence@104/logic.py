import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def pick(x,ks):
 if isinstance(x,dict):
  for k in ks:
   if N(x.get(k)) is not None:return N(x[k])
  for v in x.values():
   z=pick(v,ks)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=pick(v,ks)
   if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};err.append(n+' unavailable')
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
 try:old=json.loads((root/'evidence.json').read_text())
 except Exception:old={}
 try:b=D(json.loads((root/'balance.json').read_text()));b=D(b.get('result',b))
 except Exception:b={}
 ch=D(raw['chain']);inv=D(raw['inventory']);rs=D(raw['restock']);forum=raw['forum']
 money={'credit_wei':N(ch.get('credit_wei'),True),'balance_wei':N(b.get('balance_wei')),'gas_reserve_wei':pick(b,['gas_reserve_wei']),'pending_outgoing_wei':pick(b,['pending_outgoing_wei'])}
 fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':pick(ch,['buyer_bps','buyer_fee_bps']),'buyer_fixed':pick(ch,['buyer_fixed','buyer_fee_credits'])}
 for g,d in [('money',money),('fees',fees)]:
  for k,v in d.items():
   if v is None:err.append(g+'.'+k+' unavailable')
 rows=raw['catalog'];rows=rows if isinstance(rows,list) else D(rows).get('items',[]);cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':pick(inv,['storage_per_day_bps']) or pick(rs,['storage_per_day_bps']),'goods_hold_seconds':pick(inv,['goods_hold_seconds']) or pick(rs,['goods_hold_seconds'])}
 for k,v in rules.items():
  if v is None:err.append('rules.'+k+' unavailable')
 sd=pick(inv,['storage_due_credits','storage_due']) or pick(rs,['storage_due_credits','storage_due']);fd=pick(inv,['forum_due_credits','forum_due']) or pick(rs,['forum_due_credits','forum_due']) or pick(forum,['forum_due_credits','forum_due'])
 if sd is None:err.append('storage_due_credits unavailable')
 if fd is None:err.append('forum_due_credits unavailable')
 p=D(old.get('launch'));launch={'capital_credits':pick(inv,['capital_credits','start']) if pick(inv,['capital_credits','start']) is not None else N(p.get('capital_credits')),'acquired_units':pick(inv,['acquired_units']) if pick(inv,['acquired_units']) is not None else N(p.get('acquired_units')),'spent_credits':pick(inv,['spent_credits']) if pick(inv,['spent_credits']) is not None else N(p.get('spent_credits'))}
 for k,v in launch.items():
  if v is None:err.append('launch.'+k+' unavailable')
 nxt=pick(rs,['opens_at'])
 if nxt is None or nxt<=now:err.append('next_supply_at unavailable or stale')
 d=raw['demand'];sig=d if isinstance(d,list) else D(d).get('signals',D(d).get('events',[]))
 e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':sd,'forum_due_credits':fd,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales',[]),list) else [],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat),'observed_at':now}