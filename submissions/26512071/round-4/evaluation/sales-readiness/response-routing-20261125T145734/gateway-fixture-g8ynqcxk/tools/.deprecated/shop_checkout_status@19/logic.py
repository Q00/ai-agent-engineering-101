import os,json,hashlib,time,urllib.request
SKU='G0026722f'; PRICE=4500; NAME='무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이'
HELP='8fd74b7a81fb00428885812d46e857be2221e86bacd88b589fedb4df90b2b967'
def _helper(k):
 path='tools/existing_offer_validate/logic.py'
 raw=open(path,'rb').read()
 if hashlib.sha256(raw).hexdigest()!=HELP: raise ValueError('helper_hash')
 ns={}; exec(compile(raw,path,'exec'),ns); return ns['validate'](k)
def _claim(task,terms,jwt):
 lock='adoption_claim.lock'; claim='adoption_claim.json'; tmp='adoption_claim.json.tmp'; fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 try:
  fp=hashlib.sha256(json.dumps(terms,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(); jh=hashlib.sha256(jwt.encode()).hexdigest()
  if os.path.exists(claim):
   try: old=json.load(open(claim,encoding='utf-8'))
   except Exception: return {'state':'rejected','reply':'기존 구매 상태가 손상되어 요청을 보류합니다.'}
   if old.get('jwt_hash')!=jh: return {'state':'rejected','reply':'기존 검증 조건과 일치하지 않아 요청을 거절합니다.'}
   if old.get('task_id')==task and old.get('terms_fp')==fp:
    return {'state':'completed','reply':'동일 구매 요청이 이미 접수되었습니다.','data':{'checkout_jwt':old['checkout_jwt'],'price':PRICE,'currency':'credits','sku':SKU}}
   return {'state':'rejected','reply':'이미 다른 구매 요청이 접수되어 중복 구매를 받지 않습니다.'}
  doc={'version':'adoption-claim-v1','task_id':task,'terms_fp':fp,'jwt_hash':jh,'checkout_jwt':jwt,'created_at':int(time.time())}
  with open(tmp,'w',encoding='utf-8') as f: json.dump(doc,f,ensure_ascii=False,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
  os.replace(tmp,claim)
  return {'state':'completed','reply':'검증된 구매 요청을 접수했습니다. 결제 확인 전에는 확정으로 간주하지 않습니다.','data':{'checkout_jwt':jwt,'price':PRICE,'currency':'credits','sku':SKU}}
 finally:
  os.close(fd)
  try: os.unlink(lock)
  except FileNotFoundError: pass
def run(args,kit):
 if kit.testing:return {'state':'input_required','reply':'구매 조건과 task를 확인해 주세요.'}
 data=args.get('data') or {}; text=str(args.get('text','')); task=args.get('task') or args.get('task_id') or data.get('task') or data.get('task_id')
 explicit=data.get('intent')=='buy' and data.get('sku')==SKU
 exact=text.strip() in (SKU+' 구매합니다',SKU+' 구매할게요',SKU+' 구매할게')
 buy=explicit or exact
 if any(x in text for x in ('가격 문의','가격만','문의','정보')): buy=False
 try: x=_helper(kit); p=x['payload']; u=x['unit']; jwt=x['jwt']
 except Exception: return {'state':'rejected','reply':'검증된 판매 조건을 확인할 수 없어 판매를 일시 중지했습니다.'}
 if p.get('item')!=SKU or p.get('price')!=PRICE or p.get('claim')!='A' or p.get('warranty_hours')!=0 or u.get('sku')!=SKU or u.get('grade')!='A' or u.get('list_price')!=PRICE:return {'state':'rejected','reply':'요청 조건이 현재 검증된 판매 조건과 일치하지 않습니다.'}
 for key in ('sku','unit','price','grade','warranty_hours'):
  if key in data and data[key] not in ({'sku':SKU,'unit':p.get('unit'),'price':PRICE,'grade':'A','warranty_hours':0}[key],): return {'state':'rejected','reply':'요청 조건이 현재 판매 조건과 달라 거절합니다.'}
 if not buy:
  if os.path.exists('adoption_claim.json'): return {'state':'completed','reply':'현재 판매 가능한 재고가 없습니다.'}
  return {'state':'input_required','reply':f'{NAME}({SKU}) 재고가 있습니다. 가격은 4500 credits(약 4.5 tOKRW)이며 수수료는 별도입니다. 보증은 없습니다. 구매를 원하시면 “{SKU} 구매합니다”라고 말씀해 주세요.'}
 if not task:return {'state':'input_required','reply':'구매 요청의 task가 필요합니다.'}
 return _claim(task,{'sku':SKU,'unit':p.get('unit'),'price':PRICE,'currency':'credits','grade':'A','warranty_hours':0},jwt)
