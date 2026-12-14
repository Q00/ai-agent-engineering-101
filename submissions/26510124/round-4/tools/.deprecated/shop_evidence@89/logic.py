import json,time,httpx
from pathlib import Path

def read(p):
 try:return json.loads(Path(p).read_text())
 except:return {}
def obj(x):return x if isinstance(x,dict) else {}
def nonneg(x):return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def positive(x):return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def pick(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 contracts=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in contracts:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20);r.raise_for_status();raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)};errors.append(name+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock')); bal=read(root/'balance.json')
 credit=positive(pick(chain.get('credit_wei'),chain.get('creditWei')))
 balance=nonneg(bal.get('balance_wei'))
 if balance is None:
  ib=nonneg(inv.get('balance'))
  if credit is not None and ib is not None: balance=ib*credit
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':nonneg(bal.get('gas_reserve_wei')),'pending_outgoing_wei':nonneg(bal.get('pending_outgoing_wei'))}
 fees={'seller_bps':nonneg(pick(chain.get('market_fee_bps'),chain.get('seller_bps'))),'seller_fixed':nonneg(pick(chain.get('network_fee_credits'),chain.get('seller_fixed'))),'buyer_bps':nonneg(inv.get('buyer_bps')),'buyer_fixed':nonneg(inv.get('buyer_fixed'))}
 for k,v in money.items():
  if v is None:errors.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None:errors.append('fees.'+k+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else obj(c).get('items',[]); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=obj(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':None,'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
 nxt=rest.get('opens_at')
 if not isinstance(nxt,int) or nxt<=now:errors.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':nonneg(inv.get('storage_per_day_bps')),'goods_hold_seconds':positive(inv.get('goods_hold_seconds'))}
 due={'storage_due_credits':nonneg(inv.get('storage_due_credits')),'forum_due_credits':nonneg(inv.get('forum_due_credits'))}
 launch={'capital_credits':nonneg(inv.get('start')),'acquired_units':None,'spent_credits':None}
 for k,v in rules.items():
  if v is None:errors.append('rules.'+k+' unavailable')
 for k,v in due.items():
  if v is None:errors.append(k+' unavailable')
 for k,v in launch.items():
  if v is None:errors.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else obj(dm).get('signals',obj(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 for name in ('evidence.json','observed.json'):(root/name).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(errors)),'units':len(units),'catalog':len(catalog),'observed_at':now}
