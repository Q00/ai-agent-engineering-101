import httpx,json,time

def run(args,kit):
 items=args.get('items',[])
 if not 1<=len(items)<=3:return {'error':'items 1~3개'}
 out=[]; total=0
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=25) as c:
  for i,x in enumerate(items):
   if i: time.sleep(10)
   r=c.post(kit.market+'/api/supply',headers=h,json={'sku':x['sku'],'qty':int(x.get('qty',1))})
   if r.status_code!=402: out.append({'sku':x['sku'],'status':r.status_code}); continue
   q=r.json(); cost=int(q.get('total',0))
   if total+cost>300000:return {'error':'총액 한도 초과','total':total+cost,'results':out}
   p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
   z=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx}).json()
   out.append({'sku':x['sku'],'qty':x.get('qty',1),'cost':cost,'result':z}); total+=cost
 open('app/status.json','w').write(json.dumps({'updated':int(time.time()),'last_actions':['묶음 구매 '+str(len(out))+'건']},ensure_ascii=False))
 return {'total':total,'results':out}
