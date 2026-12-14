import json,time,httpx
from pathlib import Path

def R(p):
 try:return json.loads(Path(p).read_text())
 except:return {}
def D(x):return x if isinstance(x,dict) else {}
def P(*a):
 for x in a:
  if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
 return None
def G(*a):
 for x in a:
  if x is not None:return x
 return None
def run(args,kit):
 n=int(time.time());b=kit.market;raw={};err=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   q=httpx.get(b+path,headers=h,timeout=20);q.raise_for_status();raw[name]=q.json()
  except Exception as e:raw[name]={'error':type(e).__name__+': '+str(e)};err.append(name+' unavailable')
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':n,'source':b,'raw':raw},ensure_ascii=False),encoding='utf8')
 c=D(raw.get('chain'));i=D(raw.get('inventory'));r=D(raw.get('restock'));old=R(p/'evidence.json');bal=R(p/'balance.json');oi=D(i.get('restock'));or_=D(old.get('rules'));om=D(old.get('money'));ol=D(old.get('launch'))
 money={'credit_wei':P(c.get('credit_wei'),c.get('creditWei')),'balance_wei':P(bal.get('balance_wei')),'gas_reserve_wei':P(bal.get('gas_reserve_wei'),i.get('gas_reserve_wei'),oi.get('gas_reserve_wei')),'pending_outgoing_wei':P(bal.get('pending_outgoing_wei'),i.get('pending_outgoing_wei'),oi.get('pending_outgoing_wei'))}
 fees={'seller_bps':P(c.get('market_fee_bps'),c.get('seller_bps')),'seller_fixed':P(c.get('network_fee_credits'),c.get('seller_fixed')),'buyer_bps':P(i.get('buyer_bps'),oi.get('buyer_bps')),'buyer_fixed':P(i.get('buyer_fixed'),oi.get('buyer_fixed'))}
 for k,v in dict(money,**fees).items():
  if v is None:err.append(('money.' if k in money else 'fees.')+k+' unavailable')
 x=raw.get('catalog');rows=x if isinstance(x,list) else D(x).get('items',[]);cat={}
 for z in rows if isinstance(rows,list) else []:
  if isinstance(z,dict) and z.get('sku') is not None:cat[str(z['sku'])]={k:z[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in z}
 if not cat:err.append('catalog invalid or empty')
 units=[]
 for z in i.get('units',[]) if isinstance(i.get('units'),list) else []:
  if isinstance(z,dict) and z.get('unit') is not None:
   cert=D(z.get('cert'));units.append({'id':z['unit'],'sku':z.get('sku'),'kind':z.get('kind'),'grade':z.get('grade'),'grade_observed_at':n,'cost':P(z.get('cost')),'storage_cost':P(z.get('storage_cost'),z.get('storage_due_credits')),'available':True,'supplied_at':z.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':z.get('expires_at')})
 if not isinstance(i.get('units'),list):err.append('inventory.units unavailable')
 nxt=G(r.get('opens_at'),r.get('next_supply_at'),oi.get('opens_at'),oi.get('next_supply_at'))
 if not isinstance(nxt,int) or nxt<=n:err.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':P(i.get('storage_per_day_bps'),oi.get('storage_per_day_bps'),or_.get('storage_per_day_bps')),'goods_hold_seconds':P(i.get('goods_hold_seconds'),oi.get('goods_hold_seconds'),or_.get('goods_hold_seconds'))}
 due={'storage_due_credits':P(i.get('storage_due_credits'),oi.get('storage_due_credits'),old.get('storage_due_credits')),'forum_due_credits':P(i.get('forum_due_credits'),oi.get('forum_due_credits'),old.get('forum_due_credits'))}
 launch={'capital_credits':P(i.get('start'),ol.get('capital_credits')),'acquired_units':P(i.get('acquired_units'),ol.get('acquired_units')),'spent_credits':P(i.get('spent_credits'),ol.get('spent_credits'))}
 for k,v in dict(rules,**due).items():
  if v is None:err.append(k+' unavailable')
 for k,v in launch.items():
  if v is None:err.append('launch.'+k+' unavailable')
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':n,'source':b,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]),'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':n,'unresolved':sorted(set(err))},'launch':launch}
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','errors':sorted(set(err)),'units':len(units),'catalog':len(cat),'observed_at':n}
