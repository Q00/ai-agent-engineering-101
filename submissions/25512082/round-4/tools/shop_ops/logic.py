import httpx
def run(args,kit):
 op=args.get('op','inventory'); paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}; h={'authorization':'Bearer '+kit.token('shop')}
 if op in paths:
  r=httpx.get(kit.market+paths[op],headers=h,timeout=30); data=r.json()
  if op=='catalog' and args.get('query') and isinstance(data,list):
   terms=args['query'].split('|'); data=[x for x in data if any(t.lower() in x.get('name','').lower() for t in terms)]
  return {'status':r.status_code,'body':data}
 if op!='buy': return {'error':'unknown op'}
 qty=int(args['qty']); limit=int(args['max_total'])
 if not 1<=qty<=20 or limit<=0: return {'error':'invalid limit or quantity'}
 r=httpx.post(kit.market+'/api/supply',json={'sku':args['sku'],'qty':qty},headers=h,timeout=30)
 if r.status_code!=402: return {'status':r.status_code,'body':r.text}
 q=r.json()
 if int(q['total'])>limit: return {'error':'quote exceeds limit','quote':q}
 if args.get('grades') and any(u.get('grade') not in args['grades'] for u in q.get('units',[])): return {'error':'grade not allowed','quote':q}
 p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),'shop'); r2=httpx.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx},headers=h,timeout=90)
 return {'quote':q,'tx_hash':tx,'status':r2.status_code,'body':r2.json()}
