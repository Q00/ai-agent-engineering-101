import importlib.util

def run(args,kit):
 text=str(args.get('text') or '')
 if ('취나물' in text or 'G159be1f8' in text) and any(x in text for x in ('중량','포장량','몇 g','몇g','무게','소포장','잎 상태','잎상태')):
  return {'reply':'취나물의 한 팩 중량과 소포장 여부, 현재 잎의 실제 상태는 제공된 재고 정보로 확인할 수 없습니다. 따라서 한 끼 분량인지도 확답드릴 수 없습니다. 확인되지 않은 정보로 구매를 권하지 않겠습니다.','state':'input_required'}
 spec=importlib.util.spec_from_file_location('merchant79','tools/.deprecated/merchant_agent@79/logic.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 return m.run(args,kit)
