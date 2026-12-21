import os,json,time,hashlib,httpx,math,datetime

def run(args,kit):
 root='data/test_reservations' if kit.testing else 'data/reservations'
 os.makedirs(root,exist_ok=True)
 data=args.get('data') or {}
 if not isinstance(data,dict): data={}
 def reply(text,state='input_required',data=None):
  r={'reply':text,'state':state}
  if data is not None:r['data']=data
  return r
 if not kit.testing:
  with open('data/conversations.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'claimed_from_unverified':args.get('claimed_from'),'context_id':args.get('context_id'),'task_id':args.get('task_id'),'text':str(args.get('text') or '')[:5000]},ensure_ascii=False)+'\n')
 task=args.get('task_id')
 if not isinstance(task,str) or not task:return reply('대화의 주문 식별자를 확인할 수 없어 영수증을 드리지 못해요.')
 try:
  if kit.testing:status,inv=200,args.get('_inventory',{'units':[]})
  else:
   with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=12) as c:
    res=c.get('/api/inventory');status,inv=res.status_code,res.json()
 except Exception:return reply('재고 확인이 잠시 지연되고 있어요.')
 if status!=200 or not isinstance(inv,dict) or not isinstance(inv.get('units'),list):return reply('재고를 확인할 수 없어 영수증을 드릴 수 없어요.')
 now=int(time.time())
 def emit(payload,u):
  core={k:payload[k] for k in ('shop','item','price','task')}
  receipt=dict(payload,sig_seller=kit.sign(core,'shop'))
  exp=u.get('expires_at')
  date=datetime.datetime.fromtimestamp(exp,datetime.timezone(datetime.timedelta(hours=9))).strftime('%m월 %d일 %H:%M') if isinstance(exp,(int,float)) else '없음'
  return reply('등급 '+str(payload['claim'])+', 소비기한 '+date+', 가격 '+str(payload['price'])+'크레딧입니다. 영수증 드렸어요. 결제하시면 바로 드릴게요.',state='completed',data=receipt)
 for filename in os.listdir(root):
  if not filename.endswith('.json'):continue
  try:
   with open(os.path.join(root,filename),encoding='utf-8') as f:rec=json.load(f)
  except (OSError,ValueError):continue
  if rec.get('task')!=task:continue
  payload=rec.get('payload') or {}
  u=next((x for x in inv['units'] if isinstance(x,dict) and x.get('unit')==rec.get('unit')),None)
  if rec.get('state')!='reserved' or not u or u.get('sku')!=payload.get('item') or u.get('grade')!=payload.get('claim') or (u.get('kind')=='food' and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']<=now)):
   return reply('기존 예약의 재고를 확인할 수 없어 영수증을 다시 드리지 못해요.')
  try:return emit(payload,u)
  except Exception:return reply('기존 영수증을 다시 준비하지 못했어요.')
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
  if not isinstance(sku,str) or not sku:return reply('어서 오세요! 찾으시는 물건과 용량을 알려 주세요.')
  acceptable=[sku];oid=None
 for u in inv['units']:
  if not isinstance(u,dict) or u.get('sku') not in acceptable or not u.get('unit') or u.get('grade') not in ['A','B','C']:continue
  exp=u.get('expires_at')
  if u.get('kind')=='food' and (not isinstance(exp,(int,float)) or exp<=now+3600*float((order or {}).get('use_within_hours') or 0)):continue
  cost=u.get('cost')
  if not isinstance(cost,(int,float)) or not math.isfinite(cost) or cost<0:continue
  price=max(300,int(cost)+500,math.ceil((cost+420)/0.98))
  if order and isinstance(order.get('budget'),(int,float)) and price>order['budget']:continue
  p=root+'/'+hashlib.sha256(str(u['unit']).encode()).hexdigest()+'.json'
  try:fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  except FileExistsError:continue
  core={'shop':kit.name,'item':u['sku'],'price':price,'task':task}
  try:
   rec={'state':'reserved','unit':u['unit'],'order':oid,'task':task,'payload':dict(core,unit=u['unit'],claim=u['grade'],warranty_hours=0,private=True)}
   with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(rec,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   return emit(rec['payload'],u)
  except Exception:return reply('예약 처리에 문제가 생겨 영수증을 드리지 못했어요. 재고는 안전하게 보류합니다.')
 return reply('지금 요청에 맞는 확인된 재고가 없어요. 언제쯤 필요하신가요?')