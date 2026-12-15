import json,time,httpx
from pathlib import Path

def run(args,kit):
 sku=str(args.get('sku',''))
 if not sku:return {'ok':False,'error':'sku_required'}
 now=time.time(); p=Path('reserved_units.json')
 try: book=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 except Exception:return {'ok':False,'error':'reservation_book_unreadable'}
 rows=[]
 def walk(x):
  if isinstance(x,dict):
   if str(x.get('sku',''))==sku and any(k in x for k in ('unit','unit_id','physical_id','until','expires_at')): rows.append(x)
   for v in x.values(): walk(v)
  elif isinstance(x,list):
   for v in x: walk(v)
 walk(book)
 active=[x for x in rows if float(x.get('until',x.get('expires_at',0)) or 0)>now]
 h={'authorization':'Bearer '+kit.token('shop')}
 ir=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=15);ir.raise_for_status();raw=ir.json(); units=raw.get('units',[]) if isinstance(raw,dict) else raw
 inv=[u for u in units if isinstance(u,dict) and str(u.get('sku'))==sku]
 inv_ids={str(u.get('id',u.get('unit',u.get('unit_id','')))) for u in inv}
 reserved=[]
 for x in active:
  uid=str(x.get('unit',x.get('unit_id',x.get('physical_id','')))); reserved.append({'unit':uid,'until':x.get('until',x.get('expires_at')),'order':x.get('order'),'task':x.get('task'),'in_inventory':uid in inv_ids})
 lr=httpx.get(kit.market.rstrip('/')+'/api/ledger?after=-500',headers=h,timeout=15);lr.raise_for_status();ldata=lr.json(); ledger=ldata if isinstance(ldata,list) else ldata.get('ledger',[]) if isinstance(ldata,dict) else []
 settled=[]
 for e in ledger:
  if not isinstance(e,dict):continue
  d=e.get('data',e)
  if isinstance(d,dict) and str(d.get('sku',''))==sku and d.get('tx_hash'): settled.append({'seq':e.get('seq'),'order':d.get('order'),'unit':d.get('unit'),'tx_hash':d.get('tx_hash')})
 return {'ok':True,'now':now,'inventory_units':len(inv),'inventory_unit_ids':sorted(inv_ids),'active_reservations':reserved,'orphan_active_count':sum(not x['in_inventory'] for x in reserved),'settled':settled}
