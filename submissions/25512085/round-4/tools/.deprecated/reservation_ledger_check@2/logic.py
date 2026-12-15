import json,time,httpx
from pathlib import Path

def run(args,kit):
 sku=str(args.get('sku',''))
 if not sku: return {'ok':False,'error':'sku_required'}
 p=Path('reserved_units.json')
 try: book=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 except Exception: return {'ok':False,'error':'reservation_book_unreadable'}
 now=time.time(); rows=[]
 def walk(x):
  if isinstance(x,dict):
   if str(x.get('sku',''))==sku and any(k in x for k in ('unit','unit_id','physical_id','until','expires_at')): rows.append(x)
   for v in x.values(): walk(v)
  elif isinstance(x,list):
   for v in x: walk(v)
 walk(book)
 active=[r for r in rows if float(r.get('until',r.get('expires_at',0)) or 0)>now]
 r=httpx.get(kit.market.rstrip('/')+'/api/ledger?after=-500',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
 r.raise_for_status(); raw=r.json()
 ledger=raw if isinstance(raw,list) else raw.get('ledger',[]) if isinstance(raw,dict) else []
 hits=[]
 for e in ledger:
  if not isinstance(e,dict): continue
  d=e.get('data',e)
  if not isinstance(d,dict): continue
  if sku in json.dumps(d,ensure_ascii=False,sort_keys=True):
   hits.append({'seq':e.get('seq'),'kind':e.get('kind',d.get('kind')),'order':d.get('order'),'unit':d.get('unit'),'tx_hash':d.get('tx_hash'),'settled':bool(d.get('tx_hash'))})
 return {'ok':True,'now':now,'active_reservations':len(active),'reservations':[{'unit':x.get('unit',x.get('unit_id',x.get('physical_id'))),'until':x.get('until',x.get('expires_at')),'order':x.get('order'),'task':x.get('task')} for x in active],'ledger_hits':hits}
