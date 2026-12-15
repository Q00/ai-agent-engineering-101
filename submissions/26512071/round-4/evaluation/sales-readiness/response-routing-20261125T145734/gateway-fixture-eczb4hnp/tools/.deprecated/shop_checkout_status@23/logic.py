import os,json,hashlib,time
SKU='G0026722f'; UNIT='u-668328692249'; PRICE=4500; NAME='무타공 클립형 키친타올 걸이 행주 홀더 건조대 조리도구 거치대 주방 수건 걸이'
def run(a,k):
 if k.testing:return {'state':'input_required','reply':'구매 조건과 task를 확인해 주세요.'}
 d=a.get('data') or {}; text=str(a.get('text','')); task=a.get('task') or a.get('task_id') or d.get('task') or d.get('task_id')
 if not isinstance(d,dict): return {'state':'rejected','reply':'구매 조건이 유효하지 않습니다.'}
 conflict=any(x in text for x in ('문의','가격만','구매하지','않겠','안 살','취소'))
 explicit=d.get('intent')=='buy' and d.get('sku')==SKU
 textbuy=text.strip() in (SKU+' 구매합니다',SKU+' 구매할게요',SKU+' 구매할게')
 if conflict or (explicit and not textbuy and any(x in text for x in ('문의','가격'))): textbuy=False
 buy=(explicit or textbuy) and not conflict
 if os.path.exists('adoption_claim.json'):
  try:
   o=json.load(open('adoption_claim.json',encoding='utf-8'))
  except Exception:return {'state':'rejected','reply':'기존 구매 상태가 손상되어 보류합니다.'}
  if not isinstance(o,dict) or o.get('version')!='adoption-claim-v1':return {'state':'rejected','reply':'기존 구매 상태가 유효하지 않습니다.'}
 if not buy:return {'state':'input_required','reply':f'{NAME}({SKU}) 재고가 있습니다. 가격은 4500 credits(약 4.5 tOKRW)이며 수수료는 별도이고 보증은 없습니다. 구매하시려면 {SKU} 구매 의사를 보내 주세요.','data':{'available':1,'sku':SKU,'unit':UNIT,'name':NAME,'price':PRICE,'currency':'credits','grade':'A','claim':'A','warranty_hours':0,'tokrw':4.5}}
 if not isinstance(task,str) or not task.strip():return {'state':'input_required','reply':'구매 요청의 task가 필요합니다.'}
 try:fd=os.open('adoption_claim.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 except FileExistsError:return {'state':'rejected','reply':'동시에 처리 중인 요청이 있어 보류합니다.'}
 try:
  if os.path.exists('adoption_claim.json'):return {'state':'rejected','reply':'중복 구매 요청을 받지 않습니다.'}
  terms={'sku':SKU,'unit':UNIT,'price':PRICE,'currency':'credits','grade':'A','warranty_hours':0}; fp=hashlib.sha256(json.dumps(terms,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  o={'version':'adoption-claim-v1','task_id':task,'terms_fp':fp,'created_at':int(time.time())}
  with open('adoption_claim.json.tmp','w',encoding='utf-8') as f:json.dump(o,f,ensure_ascii=False,sort_keys=True);f.flush();os.fsync(f.fileno())
  os.replace('adoption_claim.json.tmp','adoption_claim.json');return {'state':'completed','reply':'검증된 구매 요청을 접수했습니다.','data':{'sku':SKU,'price':PRICE,'currency':'credits'}}
 finally:
  os.close(fd)
  try:os.unlink('adoption_claim.lock')
  except FileNotFoundError:pass
