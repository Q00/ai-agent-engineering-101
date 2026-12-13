import httpx

def run(args,kit):
 sku=args['sku']; qty=args['qty']
 if not isinstance(sku,str) or not isinstance(qty,int) or isinstance(qty,bool) or not 1<=qty<=20: raise ValueError('invalid sku or quantity')
 with httpx.Client(timeout=15) as c:
  cat=c.get(kit.market+'/api/catalog'); cat.raise_for_status(); raw=cat.json()
  entries=raw if isinstance(raw,list) else raw.get('items',raw.get('catalog',[]))
  matched=[x for x in entries if x.get('sku')==sku]
  r=c.post(kit.market+'/api/supply',headers={'Authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty})
  try: body=r.json()
  except Exception: body=r.text
  return {'catalog':matched,'status':r.status_code,'quote':body}
