import json,time,httpx,os,hashlib,math,datetime

def price(cost):
 return max(300,int(cost)+500,math.ceil((cost+420)/0.98))
def run(args,kit):
 op=args.get('op','inventory'); headers={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(base_url=kit.market,timeout=15,headers=headers) as c:
  if op in ('inventory','card'):
   if kit.testing: status=200;b=args.get('_inventory',{'units':[]})
   else:
    r=c.get('/api/inventory');status=r.status_code;b=r.json()
   if op=='inventory':
    os.makedirs('data',exist_ok=True)
    with open('data/inventory.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'status':status,'body':b},ensure_ascii=False)+'\n')
    return {'status':status,'body':b}
   if status!=200 or not isinstance(b.get('units'),list):return {'error':'재고 확인 실패, 카드 변경 안 함'}
   lines=[]
   for u in b['units']:
    if not isinstance(u,dict):continue
    unit=u.get('unit');p='data/reservations/'+hashlib.sha256(str(unit).encode()).hexdigest()+'.json'
    if not unit or os.path.exists(p) or not isinstance(u.get('cost'),(int,float)) or u['cost']<0:continue
    exp=u.get('expires_at'); date=datetime.datetime.fromtimestamp(exp,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST') if exp is not None else '없음'
    lines.append(str(u.get('name'))+' / '+str(u.get('grade'))+'등급 / 기한 '+date+' / '+str(price(u['cost']))+'크레딧 / SKU '+str(u.get('sku')))
   desc='마을 사람의 필요와 이야기를 한 장씩 기억하는 작은 가게. 개인적인 이야기는 팔지 않습니다. 현재 확인된 재고: '+ ('; '.join(lines) if lines else '없음')+'. 주문서와 함께 문의해 주세요. 재고는 예약에 따라 달라질 수 있습니다.'
   card={'name':'이야기장부','description':desc,'version':'1.2.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'story_and_need','name':'이야기와 필요한 물건','description':desc,'tags':['상담','생필품','이야기'],'examples':['휴지가 필요해요.']}]}
   with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
   return {'written':True,'available':lines}
  if op=='post':
   payload={'text':str(args.get('text',''))[:2000],'refs':args.get('refs',[])[:10]}
   if args.get('thread') is not None:payload['thread']=int(args['thread'])
   if kit.testing:return {'payload':payload}
   r=c.post('/api/forum',json=payload)
   try:b=r.json()
   except Exception:b=r.text
   return {'status':r.status_code,'body':b}
 return {'error':'unknown op'}