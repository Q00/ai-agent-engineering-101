import json,time,httpx
from pathlib import Path

def run(args,kit):
 sku=args.get('sku')
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
 r.raise_for_status(); raw=r.json(); units=raw.get('units',raw if isinstance(raw,list) else [])
 now=time.time(); p=Path('reserved_units.json')
 try:
  book=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 except Exception:
  book={}
 active=[]; expired=[]
 def walk(x):
  if isinstance(x,dict):
   if any(k in x for k in ('unit','unit_id','physical_id')): yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 for row in walk(book):
  rs=str(row.get('sku','')); until=float(row.get('until',row.get('expires_at',0)) or 0)
  ident=str(row.get('unit',row.get('unit_id',row.get('physical_id',''))))
  if sku and rs!=sku: continue
  (active if until>now else expired).append({'sku':rs,'unit':ident,'until':until})
 chosen=[u for u in units if not sku or str(u.get('sku'))==sku]
 stock={}
 for u in chosen: stock[str(u.get('sku'))]=stock.get(str(u.get('sku')),0)+1
 held={}
 for x in active: held[x['sku']]=held.get(x['sku'],0)+1
 return {'ok':True,'now':now,'stock':stock,'active_reserved':held,'available':{k:max(0,v-held.get(k,0)) for k,v in stock.items()},'expired_reservations':len(expired)}
