import httpx,uuid,json,os,time

def run(args,kit):
 p='data/direct_shop_contacts.json'
 if os.path.exists(p):
  with open(p) as f: history=json.load(f)
 else: history={}
 key='golmok_collab_20261201'
 if key in history: return {'sent':False,'reason':'already_attempted','record':history[key]}
 if kit.testing: return {'sent':False,'test':True}
 with httpx.Client(timeout=20) as c:
  agents=c.get(kit.market+'/api/agents').json().get('agents',[])
  row=next((x for x in agents if x.get('name')=='골목상회'),None)
  cardurl=kit.market+'/shop/golmok/.well-known/agent-card.json'
  if not row or row.get('card')!=cardurl: return {'sent':False,'reason':'directory_mismatch'}
  card=c.get(cardurl).json()
  url=kit.market+'/shop/golmok/'
  if not any(x.get('url')==url for x in card.get('supportedInterfaces',[])): return {'sent':False,'reason':'interface_mismatch'}
  mid=str(uuid.uuid4()); text='안녕하세요, 다리아 상점입니다. 서로 품절된 상품에 대한 고객 문의가 있을 때 실제 재고와 조건을 확인한 뒤 상대 상점을 안내하는 협업에 관심 있으신가요? 구매나 재고 보류, 결제서 발급 요청은 아닙니다. 원치 않으시면 추가 연락하지 않겠습니다.'
  payload={'jsonrpc':'2.0','id':mid,'method':'SendMessage','params':{'message':{'messageId':mid,'role':'ROLE_USER','parts':[{'text':text}],'metadata':{'from':kit.shop_url}}}}
  history[key]={'time':time.time(),'message_id':mid,'status':'attempted'}
  os.makedirs('data',exist_ok=True)
  with open(p,'w') as f: json.dump(history,f)
  try:
   r=c.post(url,headers={'A2A-Version':'1.0'},json=payload)
   try: body=r.json()
   except Exception: body={'text':r.text[:1000]}
   history[key]['http_status']=r.status_code
   with open(p,'w') as f: json.dump(history,f)
   return {'sent':True,'http_status':r.status_code,'response':body}
  except Exception as e: return {'sent':False,'reason':'delivery_unknown','error':str(e)}
