import httpx,time

def run(args,kit):
 items=args.get('items',[])
 if not items:
  return {'waited':0,'total':0,'results':[]}
 if not isinstance(items,list) or len(items)>3:
  return {'error':'품목은 최대 3개'}
 if kit.testing:
  return {'test':True}
 h={'authorization':'Bearer '+kit.token('shop')}
 out=[];total=0
 with httpx.Client(timeout=25) as c:
  j=c.get(kit.market+'/api/restock').json()
  now=j.get('now');opens=j.get('opens_at');closes=j.get('closes_at')
  if now is None or opens is None: return {'error':'restock 응답 이상'}
  wait=0 if now>=opens and (closes is None or now<closes) else opens-now
  if wait>170: return {'error':'너무 이름','opens_in_seconds':wait}
  if wait>0: time.sleep(wait+1)
  for i,x in enumerate(items):
   if i: time.sleep(10)
   r=c.post(kit.market+'/api/supply',headers=h,json={'sku':x['sku'],'qty':int(x.get('qty',1))})
   if r.status_code!=402:
    out.append({'sku':x['sku'],'status':r.status_code});continue
   q=r.json();cost=int(q.get('total',0))
   if total+cost>300000: return {'error':'총액 한도 초과','total':total+cost,'results':out}
   p=q['pay'];tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
   z=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
   out.append({'sku':x['sku'],'qty':x.get('qty',1),'cost':cost,'ok':z.status_code});total+=cost
 return {'waited':wait,'total':total,'results':out}
