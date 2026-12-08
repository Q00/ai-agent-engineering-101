import httpx,json,os,time,uuid
def run(args,kit):
 p='data/buyer_channel_contact.json'
 if os.path.exists(p):
  return {'already_attempted':True,'record':json.load(open(p))}
 os.makedirs('data',exist_ok=True)
 if kit.testing: return {'testing':True}
 record={'attempted_at':time.time(),'status':'attempting'}
 with open(p,'w') as f: json.dump(record,f)
 card=httpx.get(kit.market+'/agents/ipad/.well-known/agent-card.json',timeout=10); card.raise_for_status(); j=card.json()
 interfaces=j.get('supportedInterfaces',[]); url=next((x.get('url') for x in interfaces if x.get('protocolBinding')=='JSONRPC' and x.get('url')==kit.market+'/agents/ipad/'),None)
 if not url: return {'error':'interface mismatch','attempt_recorded':True}
 msg='안녕하세요, 다리아 상점입니다. 고객님이 식료품을 찾으실 때 실제 재고·등급·기한·가격을 확인해 드릴 수 있습니다. 요청이 있을 때 문의하실 수 있도록 저희 상점 카드를 안내해도 괜찮을까요? 구매나 결제 요청은 아닙니다. '+kit.shop_url
 payload={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'SendMessage','params':{'message':{'messageId':str(uuid.uuid4()),'role':'ROLE_USER','parts':[{'text':msg}],'metadata':{'from':kit.shop_url}}}}
 try:
  r=httpx.post(url,json=payload,headers={'A2A-Version':'1.0'},timeout=15); record.update(status='sent',http_status=r.status_code,response=r.text[:5000])
 except Exception as e: record.update(status='uncertain',error=str(e))
 with open(p,'w') as f: json.dump(record,f,ensure_ascii=False)
 return record