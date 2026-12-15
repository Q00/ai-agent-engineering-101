import httpx,uuid

def run(args,kit):
 base=kit.shop_url.rstrip('/'); context=str(uuid.uuid4());out=[]
 texts=[args.get('product','신라명과 단팥빵 재고와 가격, 등급 알려주세요. 정보만 알려주세요.'),args.get('followup','그 상품 결제서 주세요'),args.get('confirmation','SKU G78043c87 B등급 7500크레딧으로 구매할게요. 결제서 주세요.')]
 with httpx.Client(timeout=35) as c:
  for text in texts:
   msg={'role':'user','messageId':str(uuid.uuid4()),'contextId':context,'parts':[{'kind':'text','text':text}]}
   body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':msg}}
   if kit.testing: out.append({'body':body});continue
   r=c.post(base+'/',json=body);out.append({'status':r.status_code,'response':r.json()})
 return {'context':context,'turns':out}
