def test(run,kit):
 g=run.__globals__; clean=g['clean']; n=g['normalize']
 original={'reply':'지금은 요청하신 조건에 맞는 재고가 없습니다. 보유 품목: 둥굴레차·단팥빵. SKU나 중량(2kg, 20구)을 알려주시면 바로 확인해 드리겠습니다.','state':'input_required'}
 r=clean(original); assert '둥굴레차' not in r['reply'] and 'SKU나 중량' in r['reply'] and '둥굴레차' in original['reply']
 checkout={'reply':'상품과 결제서','data':{'checkout_jwt':'signed'},'state':'completed'}
 assert clean(checkout)==checkout
 assert clean({'reply':'보유 품목: 상품'})['reply']=='보유 품목: 상품'
 assert 'data' not in run({'text':'결제서 발급하지 마세요'},kit)
 assert '확인할 수 없습니다' in run({'text':'취나물 중량'},kit)['reply']
 assert n({'text':'실큰두부 가격'})['text'].startswith('G5c96ee78 ')
 assert n({'text':'실큰두부 말고 다른 것'})['text']=='실큰두부 말고 다른 것'
 assert n({'text':'쌈채소 가격'})['text'].startswith('G1f5bc355 ')
 import importlib.util
 spec=importlib.util.spec_from_file_location('merchant79','tools/.deprecated/merchant_agent@79/logic.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); assert callable(m.run)
