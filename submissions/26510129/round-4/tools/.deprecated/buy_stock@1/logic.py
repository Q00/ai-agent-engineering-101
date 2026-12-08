import httpx,json,time

def run(args,kit):
 sku=args.get('sku'); qty=int(args.get('qty',1))
 if not sku or qty<1 or qty>3: return {'error':'qty는 1~3, sku 필수'}
 h={'authorization':'Bearer '+kit.token('shop')}; u=kit.market+'/api/supply'
 with httpx.Client(timeout=20) as c:
  r=c.post(u,headers=h,json={'sku':sku,'qty':qty})
  if r.status_code!=402: return {'status':r.status_code,'body':r.json()}
  q=r.json(); total=int(q.get('total',0))
  if total>300000: return {'error':'승인 한도 초과','total':total,'quote':q.get('quote')}
  p=q['pay']; tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
  r2=c.post(u,headers=h,json={'quote':q['quote'],'tx_hash':tx})
  result=r2.json()
 open('app/status.json','w').write(json.dumps({'updated':int(time.time()),'shop_wallet':kit.address('shop'),'last_actions':[f'{sku} {qty}개 입고 완료']},ensure_ascii=False))
 return {'purchase':result,'tx_hash':tx}
