import json,os,fcntl,httpx

def run(args,kit):
 try:
  unit=args.get('unit'); grade=args.get('grade')
  if not unit or grade not in ('A','B','C'): return {'ok':False,'error':'invalid unit or grade'}
  if kit.testing:
   mock=args.get('_mock',{}); card=mock.get('card',{}); inv=mock.get('inventory',[])
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); inv=r.json()
   with open('card.json',encoding='utf-8') as f: card=json.load(f)
  if isinstance(inv,dict): inv=inv.get('units',inv.get('inventory',[]))
  hit=next((x for x in inv if isinstance(x,dict) and x.get('unit')==unit),None)
  if hit and (hit.get('sku')!=args.get('sku') or hit.get('grade')!=grade): return {'ok':False,'error':'inventory mismatch'}
  if not hit and args.get('quantity')!=0: return {'ok':False,'error':'unit not in inventory'}
  item={k:args[k] for k in ('sku','name','unit','grade','price','quantity','purchase_method')}
  arr=card.get('products',[]); arr=arr if isinstance(arr,list) else []
  out=[]; placed=False
  for x in arr:
   if not isinstance(x,dict) or x.get('sku')=='T': continue
   if x.get('unit')==unit:
    if not placed: out.append(item); placed=True
   else: out.append(x)
  if not placed: out.append(item)
  card['products']=out
  if not kit.testing:
   lock=open('card.json.lock','a+')
   try:
    fcntl.flock(lock,fcntl.LOCK_EX)
    with open('card.json.tmp','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace('card.json.tmp','card.json')
   except Exception:
    try: os.unlink('card.json.tmp')
    except OSError: pass
    raise
   finally: lock.close()
  return {'ok':True,'key':'products','count':len(out),'products':out}
 except Exception as e:
  try:
   if not kit.testing and os.path.exists('card.json.tmp'): os.unlink('card.json.tmp')
  except OSError: pass
  return {'ok':False,'error':str(e)}
