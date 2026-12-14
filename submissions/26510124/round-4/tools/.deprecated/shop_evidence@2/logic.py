import json,time,httpx
from pathlib import Path

def get(u,h=None):
 try:
  r=httpx.get(u,headers=h or {},timeout=20)
  try:b=r.json()
  except:b=r.text[:2000]
  return {'status':r.status_code,'body':b}
 except Exception as e:return {'status':None,'error':str(e)}
def obj(x):return x if isinstance(x,dict) else {}
def first(d,*ks):
 for k in ks:
  if k in d:return d[k]
 return None
def run(args,kit):
 b=kit.market; raw={}
 for k,p in [('chain','/api/chain'),('catalog','/api/catalog'),('demand','/api/demand'),('restock','/api/restock'),('supply','/api/supply-prices')]:raw[k]=get(b+p)
 try:raw['inventory']=get(b+'/api/inventory',{'authorization':'Bearer '+kit.token('shop')})
 except Exception as e:raw['inventory']={'status':None,'error':str(e)}
 ch=obj(raw['chain'].get('body')); ca=obj(raw['catalog'].get('body')); dm=obj(raw['demand'].get('body')); rs=obj(raw['restock'].get('body')); iv=obj(raw['inventory'].get('body'))
 units=first(iv,'units','inventory') or []; units=units if isinstance(units,list) else []
 catalog=first(ca,'catalog','items','products') or {}; catalog=catalog if isinstance(catalog,dict) else {}
 signals=first(dm,'demand_signals','signals','events') or []; signals=signals if isinstance(signals,list) else []
 now=int(time.time()); addr=None
 try:addr=kit.address('shop')
 except:pass
 money={'credit_wei':first(ch,'credit_wei'),'balance_wei':first(ch,'balance_wei') or first(iv,'balance_wei'),'gas_reserve_wei':first(ch,'gas_reserve_wei') or 0,'pending_outgoing_wei':0}
 fees=first(ch,'fees') or {}; fees=fees if isinstance(fees,dict) else {}
 rules=first(rs,'rules') or {}; rules=rules if isinstance(rules,dict) else {}
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':rules,'units':units,'catalog':catalog,'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':first(iv,'start','start_capital') or 0,'acquired_units':0,'spent_credits':0},'sales':[],'demand_signals':signals}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return out