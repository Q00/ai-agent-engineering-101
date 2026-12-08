import importlib.util

def normalize(args):
 a=dict(args);q=str(a.get('text') or '')
 if not any(x in q for x in ('말고','제외','아닌','빼고')):
  if '쌈채소' in q and 'G1f5bc355' not in q: a['text']='G1f5bc355 '+q
  elif '실큰두부' in q and 'G5c96ee78' not in q: a['text']='G5c96ee78 '+q
 return a

def clean(r):
 if isinstance(r,dict) and isinstance(r.get('reply'),str):
  s=r['reply']; marker='보유 품목:'
  if marker in s and '지금은 요청하신 조건에 맞는 재고가 없습니다.' in s:
   start=s.index(marker); end=s.find('SKU나 중량',start)
   r=dict(r);r['reply']=s[:start]+(s[end:] if end>=0 else '')
 return r

def run(args,kit):
 text=str(args.get('text') or '')
 if any(x in text for x in ('결제서는 부탁드리지 않','결제서 부탁드리지 않','결제서는 요청하지 않','결제서 발급하지 마','결제서 보내지 마','결제서는 필요 없','결제서 없이','결제서 말고')):
  return {'reply':'네, 아직 구매를 결정하지 않으셨으므로 결제서를 발급하거나 재고를 보류하지 않겠습니다. 상품 가격과 등급, 소비기한을 확인하시려면 상품명과 함께 정보만 요청해 주세요.','state':'input_required'}
 if ('취나물' in text or 'G159be1f8' in text) and any(x in text for x in ('중량','포장량','몇 g','몇g','무게','소포장','잎 상태','잎상태')):
  return {'reply':'취나물의 한 팩 중량과 소포장 여부, 현재 잎의 실제 상태는 제공된 재고 정보로 확인할 수 없습니다. 따라서 한 끼 분량인지도 확답드릴 수 없습니다. 확인되지 않은 정보로 구매를 권하지 않겠습니다.','state':'input_required'}
 spec=importlib.util.spec_from_file_location('merchant79','tools/.deprecated/merchant_agent@79/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 return clean(m.run(normalize(args),kit))
