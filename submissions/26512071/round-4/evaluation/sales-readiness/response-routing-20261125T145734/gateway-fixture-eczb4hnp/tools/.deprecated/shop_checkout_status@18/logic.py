import os,json,hashlib,time,urllib.request
SKU='G0026722f'
NAME='무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이'
PRICE=4500

def _inv(k):
 r=urllib.request.Request(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')})
 with urllib.request.urlopen(r,timeout=10) as z:return json.loads(z.read())
def _termsfp(x):
 return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def _claim(k,task,terms,jwthash):
 lock='adoption_claim.lock'; claim='adoption_claim.json'; tmp='adoption_claim.json.tmp'
 fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 try:
  fp=_termsfp(terms)
  if os.path.exists(claim):
   try:
    with open(claim,encoding='utf-8') as f: old=json.load(f)
   except Exception: return {'state':'rejected','reply':'기존 구매 상태를 확인할 수 없어 요청을 안전하게 보류합니다.'}
   if old.get('task_id')==task and old.get('terms_fp')==fp:
    return {'state':'completed','reply':'동일 구매 요청이 이미 접수되었습니다. 기존 검증 결과를 사용합니다.','data':{'jwt_hash':old.get('jwt_hash')}}
   return {'state':'rejected','reply':'이미 다른 구매 요청이 접수되어 중복 구매를 받지 않습니다.'}
  doc={'version':'adoption-claim-v1','task_id':task,'terms_fp':fp,'jwt_hash':jwthash,'created_at':int(time.time())}
  with open(tmp,'w',encoding='utf-8') as f:
   json.dump(doc,f,ensure_ascii=False,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
  os.replace(tmp,claim)
  return {'state':'completed','reply':'구매 요청을 검증된 조건으로 접수했습니다. 결제 확인 전에는 확정으로 간주하지 않습니다.','data':{'jwt_hash':jwthash}}
 finally:
  os.close(fd)
  try: os.unlink(lock)
  except FileNotFoundError: pass

def run(args,kit):
 text=str(args.get('text','')); data=args.get('data') or {}; task=args.get('task_id') or data.get('task_id')
 buy=(data.get('intent')=='buy' and data.get('sku')==SKU) or (SKU in text and ('구매합니다' in text or '구매할게' in text))
 if kit.testing:
  return {'state':'input_required','reply':'구매 조건과 task_id를 확인해 주세요.'}
 try: inv=_inv(kit)
 except Exception: return {'state':'rejected','reply':'현재 재고를 확인할 수 없어 판매를 일시 중지했습니다.'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 u=next((x for x in units if x.get('sku')==SKU and x.get('available',True)),None)
 if not buy:
  if u:return {'state':'input_required','reply':f'{NAME}({SKU}) 재고가 있습니다. 가격은 {PRICE} credits(약 4.5 tOKRW)이며 수수료는 별도입니다. 보증은 없습니다. 구매를 원하시면 “{SKU} 구매합니다”라고 말씀해 주세요.'}
  return {'state':'completed','reply':'현재 판매 가능한 재고가 없습니다.'}
 if not task:return {'state':'input_required','reply':'구매 요청의 task_id가 필요합니다.'}
 if not u:return {'state':'rejected','reply':'현재 해당 상품의 판매 가능한 재고가 없습니다.'}
 try:
  from existing_offer_validate import validate
  x=validate(kit); jwt=x['jwt']; p=x['payload']
  if p.get('item')!=SKU or p.get('price')!=PRICE:return {'state':'rejected','reply':'검증된 판매 조건과 요청 상품이 일치하지 않습니다.'}
  return _claim(kit,task,{'sku':SKU,'unit':p.get('unit'),'price':PRICE,'currency':'credits','warranty_hours':0},hashlib.sha256(jwt.encode()).hexdigest())
 except Exception:return {'state':'rejected','reply':'검증된 구매 권한을 확인할 수 없어 요청을 거절합니다.'}
