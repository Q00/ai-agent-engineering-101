import httpx,json,time,hashlib,base64,fcntl,os

def run(args,kit):
 b=args.get('body')
 if not isinstance(b,dict) or set(b)!={'order','checkout_jwt','checkout_mandate','payment_mandate'}:return {'error':'complete settlement body required'}
 pm=b.get('payment_mandate');cm=b.get('checkout_mandate');jwt=b.get('checkout_jwt')
 if not isinstance(jwt,str) or not isinstance(pm,dict) or not isinstance(cm,dict) or not isinstance(pm.get('mandate'),dict) or not isinstance(cm.get('mandate'),dict) or not isinstance(pm.get('sig'),str) or not isinstance(cm.get('sig'),str):return {'error':'invalid mandates'}
 p=pm['mandate'];c=cm['mandate'];h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=');shop_url=kit.shop_url
 if not isinstance(shop_url,str) or not shop_url or not isinstance(p.get('payee'),str) or p['payee'].rstrip('/')!=shop_url.rstrip('/') or p.get('checkout_hash')!=h or c.get('checkout_hash')!=h or c.get('checkout_jwt')!=jwt or p.get('vct')!='mandate.payment.1' or c.get('vct')!='mandate.checkout.1' or p.get('order')!=c.get('order'):return {'error':'mandate binding mismatch'}
 key=hashlib.sha256(kit.canon(b)).hexdigest();status=0;result={}
 with httpx.Client(timeout=15) as client:
  for attempt in range(2):
   try:
    r=client.post(kit.market+'/api/settle',headers={'authorization':'Bearer '+kit.token('shop')},json=b);status=r.status_code
    try:result=r.json()
    except ValueError:result={'error':'non-json'}
    if not isinstance(result,dict):result={'error':'unexpected response'}
   except httpx.HTTPError:status=0;result={'error':'uncertain'}
   if status not in (0,503):break
 settled=status==200 and result.get('settled') is True;matched=0;update_error=None
 if settled and not kit.testing:
  try:
   with open('sale.lock','a+') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    try:
     with open('sale-reservations.json',encoding='utf-8') as f:reservations=json.load(f)
    except FileNotFoundError:reservations={}
    for uid,record in reservations.items():
     if isinstance(record,dict) and record.get('checkout_jwt')==jwt:
      record['status']='settled';record['settled_at']=int(time.time());record['settlement_body_hash']=key;matched+=1
    if matched:
     with open('sale-reservations.json','w',encoding='utf-8') as f:json.dump(reservations,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  except (OSError,ValueError,TypeError) as e:update_error=type(e).__name__
 event={'ts':time.time(),'body_hash':key,'status':status,'settled':settled,'tx_hash':p.get('tx_hash'),'matched_reservations':matched,'update_error':update_error,'needs_recovery':not settled or bool(update_error)}
 if not kit.testing:
  with open('settlement-events.jsonl','a') as f:f.write(json.dumps(event)+'\n')
  with open('strategy-events.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':event['ts'],'observation':'mandate 결합 검사 후 공식 clearing 검증','choice':'동일 본문 정산 재시도 및 성공 예약 갱신','expected':'중복 없는 정산','actual':event},ensure_ascii=False)+'\n')
 return {'status':status,'result':result,'body_hash':key,'needs_recovery':event['needs_recovery'],'reservation_update_error':update_error}
