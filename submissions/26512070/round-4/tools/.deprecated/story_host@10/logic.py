import os,json,time,hashlib,uuid,httpx,math

def run(args,kit):
 root='data/test_reservations' if kit.testing else 'data/reservations';os.makedirs(root,exist_ok=True)
 data=args.get('data') or {}
 if not isinstance(data,dict):data={}
 def reply(text,state='input_required',data=None):
  r={'reply':text,'state':state}
  if data is not None:r['data']=data
  return r
 def api(method,path,body=None):
  if kit.testing:
   if path=='/api/inventory':return 200,args.get('_inventory',{'units':[]})
   if path=='/api/settle':return args.get('_settle_status',200),args.get('_settle',{})
   return 404,{}
  with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=12) as c:
   r=c.request(method,path,json=body) if body is not None else c.request(method,path)
   return r.status_code,r.json()
 def save(p,obj):
  tmp=p+'.'+uuid.uuid4().hex+'.tmp'
  with open(tmp,'w',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 if not kit.testing:
  with open('data/conversations.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'claimed_from_unverified':args.get('claimed_from'),'context_id':args.get('context_id'),'task_id':args.get('task_id'),'text':str(args.get('text') or '')[:5000]},ensure_ascii=False)+'\n')
 if all(k in data for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')) and isinstance(data.get('checkout_jwt'),str):
  found=None
  for name in os.listdir(root):
   if not name.endswith('.json'):continue
   p=root+'/'+name
   try:
    with open(p,encoding='utf-8') as f:r=json.load(f)
    if r.get('jwt')==data['checkout_jwt'] and (not r.get('order') or str(r['order'])==str(data['order'])):found=(p,r);break
   except (OSError,ValueError):continue
  if not found:return reply('확인된 예약과 일치하지 않아 정산할 수 없어요.')
  p,r=found
  if r.get('state')=='settled':return reply('이미 정산이 확인된 거래예요.','completed',r.get('receipt'))
  try:status,result=api('POST','/api/settle',{k:data[k] for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')})
  except Exception:return reply('정산 확인이 지연되고 있어요. 같은 결제 정보로 다시 요청해 주세요.')
  receipt=result.get('mandate_receipt') or {}
  if status==200 and result.get('settled') is True and str(receipt.get('unit'))==str(r['unit']) and str(receipt.get('order'))==str(data['order']):
   r['state']='settled';r['order']=data['order'];r['receipt']=result;save(p,r)
   return reply('정산이 확인됐어요. 찾아주셔서 고맙습니다! 다음에는 무엇이 필요하신가요?','completed',result)
  return reply('아직 정산을 확인하지 못했어요. 예약은 안전하게 유지할게요.')
 order=data.get('order');order=order if isinstance(order,dict) else None
 if order:
  acceptable=order.get('acceptable');oid=order.get('order')
  if not oid or not isinstance(acceptable,list) or not acceptable:return reply('주문서의 주문번호와 허용 상품을 확인해 주세요.')
  if not isinstance(order.get('expires'),(int,float)) or order['expires']<=time.time():return reply('주문 기한을 확인해 주세요.')
 else:
  text=str(args.get('text') or '');sku=data.get('sku') or data.get('item')
  if not sku:
   for term,code in [('휴지','Ge7c7a1f6'),('크리넥스','Ge7c7a1f6'),('취나물','G159be1f8'),('둥굴레','G0746760c'),('콩나물','G7debc60c'),('생수','G00b8acf0'),('고구마스틱','G010b96aa'),('실큰두부','G5c96ee78'),('두부','G5c96ee78'),('허브차','G11a4a7fe'),('토장찌개양념','G62e663e3'),('계란','Gab7c8b3d'),('달걀','Gab7c8b3d'),('쌀 2kg','G3c4127d8'),('쌀2kg','G3c4127d8'),('쌀 5kg','G08f8a849'),('쌀5kg','G08f8a849')]:
    if term in text:sku=code;break
  if not isinstance(sku,str) or not sku:return reply('어서 오세요! 찾으시는 물건과 용량을 알려 주세요. 등급과 기한은 가게 카드에서 확인하실 수 있어요.')
  acceptable=[sku];oid=None
 try:status,inv=api('GET','/api/inventory')
 except Exception:return reply('재고 확인이 잠시 지연되고 있어요.')
 if status!=200 or not isinstance(inv.get('units'),list):return reply('재고를 확인할 수 없어 결제서를 드릴 수 없어요.')
 now=int(time.time())
 for u in inv['units']:
  if not isinstance(u,dict) or u.get('sku') not in acceptable or not u.get('unit') or u.get('grade') not in ['A','B','C']:continue
  exp=u.get('expires_at')
  if u.get('kind')=='food' and (not isinstance(exp,(int,float)) or exp<=now+3600*float((order or {}).get('use_within_hours') or 0)):continue
  cost=u.get('cost')
  if not isinstance(cost,(int,float)) or cost<0:continue
  price=max(300,int(cost)+500,math.ceil((cost+420)/0.98))
  if order and isinstance(order.get('budget'),(int,float)) and price>order['budget']:continue
  p=root+'/'+hashlib.sha256(str(u['unit']).encode()).hexdigest()+'.json'
  try:fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  except FileExistsError:continue
  payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'warranty_hours':0,'private':True}
  if u.get('cert') is not None:payload['cert']=u['cert']
  rec={'state':'reserved','unit':u['unit'],'order':oid,'payload':payload}
  try:
   with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(rec,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   jwt=kit.sign_jwt(payload,'shop');rec['jwt']=jwt;save(p,rec)
  except Exception:return reply('예약 처리에 문제가 생겨 결제서를 드리지 못했어요. 재고는 안전하게 보류합니다.')
  return reply('찾으시는 물건이 있어요! 등급 '+u['grade']+', 기한 '+(str(exp)+'(유닉스 초)' if exp is not None else '없음')+', 가격 '+str(price)+'크레딧입니다. 언제 필요하신가요?',data={'checkout_jwt':jwt,'checkout':payload})
 return reply('지금 요청에 맞는 확인된 재고가 없어요. 언제쯤 필요하신가요?')