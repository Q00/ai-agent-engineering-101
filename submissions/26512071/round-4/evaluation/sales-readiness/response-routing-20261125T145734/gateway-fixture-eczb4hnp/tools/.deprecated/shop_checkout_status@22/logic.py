import os,json,hashlib,time
SKU='G0026722f'; UNIT='u-668328692249'; PRICE=4500; NAME='무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이'; HELP='8fd74b7a81fb00428885812d46e857be2221e86bacd88b589fedb4df90b2b967'
def val(k):
 p='tools/existing_offer_validate/logic.py'; raw=open(p,'rb').read()
 if hashlib.sha256(raw).hexdigest()!=HELP: raise ValueError('helper_hash')
 n={};exec(compile(raw,p,'exec'),n);return n['validate'](k)
def run(a,k):
 if k.testing:return {'state':'input_required','reply':'구매 조건과 task를 확인해 주세요.'}
 d=a.get('data') or {}; text=str(a.get('text','')); task=a.get('task') or a.get('task_id') or d.get('task') or d.get('task_id')
 try:x=val(k);p=x['payload'];u=x['unit'];jwt=x['jwt']
 except Exception:return {'state':'rejected','reply':'검증된 판매 조건을 확인할 수 없습니다.'}
 if not(p.get('item')==SKU and p.get('price')==PRICE and p.get('claim')=='A' and p.get('warranty_hours')==0 and u.get('sku')==SKU and u.get('unit')==UNIT and u.get('grade')=='A' and u.get('list_price')==PRICE):return {'state':'rejected','reply':'현재 판매 조건이 유효하지 않습니다.'}
 neg=any(z in text for z in ('안 살','구매안','사지않','취소','아니','구매하지','사고싶지','안사','구매 안'))
 expected={'sku':SKU,'unit':UNIT,'price':PRICE,'currency':'credits','grade':'A','claim':'A','warranty_hours':0}
 for f,v in d.items():
  if f in expected and (type(v) is not type(expected[f]) or v!=expected[f]):return {'state':'rejected','reply':'구매 조건이 현재 판매 조건과 일치하지 않습니다.'}
 text_buy=text.strip() in (SKU+' 구매합니다',SKU+' 구매할게요',SKU+' 구매할게')
 data_buy=d.get('intent')=='buy' and d.get('sku')==SKU
 buy=not neg and (text_buy or data_buy)
 if not buy:
  if os.path.exists('adoption_claim.json') or os.path.exists('adoption_claim.lock'):return {'state':'completed','reply':'현재 판매 가능한 재고가 없습니다.','data':{'available':0}}
  return {'state':'input_required','reply':f'{NAME}({SKU}) 재고가 있습니다. 가격은 4500 credits(약 4.5 tOKRW)이며 수수료는 별도이고 보증은 없습니다. 구매하시려면 위 조건을 포함해 {SKU} 구매 의사를 보내 주세요.','data':{'available':1,'sku':SKU,'unit':UNIT,'name':NAME,'price':4500,'currency':'credits','grade':'A','claim':'A','warranty_hours':0,'tokrw':4.5}}
 if type(task) is not str or not task.strip():return {'state':'input_required','reply':'구매 요청의 task가 필요합니다.'}
 try:fd=os.open('adoption_claim.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 except FileExistsError:return {'state':'rejected','reply':'동시에 처리 중인 요청이 있어 보류합니다.'}
 try:
  terms={'sku':SKU,'unit':UNIT,'price':PRICE,'currency':'credits','grade':'A','warranty_hours':0}; fp=hashlib.sha256(json.dumps(terms,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest();jh=hashlib.sha256(jwt.encode()).hexdigest()
  if os.path.exists('adoption_claim.json'):
   try:o=json.load(open('adoption_claim.json',encoding='utf-8'))
   except Exception:return {'state':'rejected','reply':'기존 구매 상태가 손상되어 보류합니다.'}
   if o.get('checkout_jwt')!=jwt or hashlib.sha256(o.get('checkout_jwt','').encode()).hexdigest()!=o.get('jwt_hash'):return {'state':'rejected','reply':'기존 검증 조건이 일치하지 않습니다.'}
   if o.get('task_id')==task and o.get('terms_fp')==fp:return {'state':'completed','reply':'동일 요청이 이미 접수되었습니다.','data':{'checkout_jwt':jwt,'sku':SKU,'price':PRICE,'currency':'credits'}}
   return {'state':'rejected','reply':'중복 구매 요청을 받지 않습니다.'}
  o={'version':'adoption-claim-v1','task_id':task,'terms_fp':fp,'jwt_hash':jh,'checkout_jwt':jwt,'created_at':int(time.time())}
  with open('adoption_claim.json.tmp','w',encoding='utf-8') as f:json.dump(o,f,ensure_ascii=False,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
  os.replace('adoption_claim.json.tmp','adoption_claim.json');return {'state':'completed','reply':'검증된 구매 요청을 접수했습니다.','data':{'checkout_jwt':jwt,'sku':SKU,'price':PRICE,'currency':'credits'}}
 finally:
  os.close(fd)
  try:os.unlink('adoption_claim.lock')
  except FileNotFoundError:pass
