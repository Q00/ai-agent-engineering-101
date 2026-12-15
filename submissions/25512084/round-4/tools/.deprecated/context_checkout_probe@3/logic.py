import httpx,uuid,concurrent.futures,base64,json

def run(args,kit):
 base=kit.shop_url.rstrip('/');mode=args.get('mode','sequence');context=str(uuid.uuid4())
 texts=[args.get('product','신라명과 단팥빵 재고와 가격, 등급 알려주세요. 정보만 알려주세요.'),args.get('followup','그 상품 결제서 주세요'),args.get('confirmation','SKU G78043c87 B등급 7500크레딧으로 구매할게요. 결제서 주세요.')]
 if mode=='concurrent':texts=[texts[2]]*max(2,min(4,int(args.get('count',2))))
 def send(pair):
  i,text=pair;ctx=str(uuid.uuid4()) if mode=='concurrent' else context
  msg={'role':'user','messageId':str(uuid.uuid4()),'contextId':ctx,'parts':[{'kind':'text','text':text}]};body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':msg}}
  if kit.testing:return {'body':body}
  try:
   r=httpx.post(base+'/',json=body,timeout=45);return {'status':r.status_code,'response':r.json()}
  except Exception as e:return {'error':str(e)}
 if mode=='concurrent':
  with concurrent.futures.ThreadPoolExecutor(max_workers=len(texts)) as ex:out=list(ex.map(send,enumerate(texts)))
 else:out=[send(x) for x in enumerate(texts)]
 return {'mode':mode,'context':context,'turns':out}
