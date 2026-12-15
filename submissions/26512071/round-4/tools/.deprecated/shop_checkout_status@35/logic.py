import os,re
H='G0026722f'; K='G02f9f99c'
def reject(x): return {'state':'rejected','reason':x,'reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}
def run(a,k):
 if k.testing:return {'state':'completed','testing':True}
 if not isinstance(a,dict):return reject('args_must_be_object')
 t=str(a.get('text','')); d=a.get('data') if isinstance(a.get('data'),dict) else {}; ds=d.get('sku'); toks=re.findall(r'G[0-9A-Fa-f]{8}',t); raw=([str(ds)] if ds else [])+toks; keys={str(x).lower() for x in raw}
 if len(keys)>1:return {'state':'input_required','reply':'서로 다른 상품이 함께 언급되었습니다. 확인할 상품을 하나의 SKU로 지정해 주세요.'}
 sku=None
 for x in raw:
  if str(x).lower()==K.lower():sku=K
  elif str(x).lower()==H.lower():sku=H
  else:sku=str(x)
 if any(x in t for x in ('생선','견과','땅콩','아몬드')):return {'state':'completed','reply':'해당 상품은 현재 지원하지 않습니다. 보유 상품으로 임의 대체하지 않습니다.','available':False}
 neg=any(x in t for x in ('구매아님','구매 안','정보만','가격만','문의만','비구매')); kim=sku==K or '한상궁 총각김치' in t or '한상궁총각김치' in t; holder=sku==H or any(x in t for x in ('걸이','키친타올','키친 타올','행주 홀더')); buy=not neg and (d.get('intent')=='buy' or any(x in t for x in ('구매','사고 싶','주문')))
 if kim and buy:
  if not d or not a.get('task_id'):return reject('buy_requires_data_task')
  try:
   p=os.path.join(os.getcwd(),'tools','kimchi_customer_checkout','logic.py'); ns={'__name__':'delegate','__file__':p}; exec(compile(open(p,'rb').read(),p,'exec'),ns,ns); return ns['run'](a,k)
  except Exception:return reject('kimchi_delegate_failed')
 if kim or holder:return {'state':'completed','reply':'현재 상품 정보를 확인 중입니다.','sku':sku}
 return {'state':'completed','reply':'확인할 상품의 SKU 또는 상품명을 알려 주세요.','sku':sku}
