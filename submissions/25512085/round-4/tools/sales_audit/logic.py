import json,time,httpx
from pathlib import Path

def run(args,kit):
 sku=args.get('sku')
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
 r.raise_for_status(); raw=r.json(); units=raw.get('units',raw if isinstance(raw,list) else [])
 now=time.time(); p=Path('reserved_units.json')
 try: book=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 except Exception: book={}
 rows=[]
 def walk(x):
  if isinstance(x,dict):
   if any(k in x for k in ('unit','unit_id','physical_id')): rows.append(x)
   for v in x.values(): walk(v)
  elif isinstance(x,list):
   for v in x: walk(v)
 walk(book)
 active=[];expired=[]
 for row in rows:
  rs=str(row.get('sku',''))
  if sku and rs!=str(sku): continue
  until=float(row.get('until',row.get('expires_at',0)) or 0)
  ident=str(row.get('unit',row.get('unit_id',row.get('physical_id',''))))
  rec={'sku':rs,'unit':ident,'until':until,'order':row.get('order'),'task':row.get('task')}
  (active if until>now else expired).append(rec)
 unique={}
 for x in active:
  key=(x['sku'],x['unit'])
  if key not in unique: unique[key]=x
 chosen=[u for u in units if not sku or str(u.get('sku'))==str(sku)]
 stock={}
 for u in chosen: stock[str(u.get('sku'))]=stock.get(str(u.get('sku')),0)+1
 held={}
 for rs,_ in unique: held[rs]=held.get(rs,0)+1
 return {'ok':True,'now':now,'stock':stock,'active_reservation_rows':len(active),'unique_active_reserved':held,'duplicate_active_rows':max(0,len(active)-len(unique)),'available':{k:max(0,v-held.get(k,0)) for k,v in stock.items()},'expired_reservations':len(expired)}
