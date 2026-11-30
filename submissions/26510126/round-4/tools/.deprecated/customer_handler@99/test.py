import json
from pathlib import Path

def test(run,kit):
 Path('test_prices.json').write_text('{}',encoding='utf-8')
 Path('test_checkout_locks.json').write_text('{}',encoding='utf-8')
 res=run({'text':'상품명은 코스트코 커클랜드 플레인 무지방 그릭 요거트 907g x 1통(Ga3762b06)입니다. 지금 실제 재고가 있나요? 한 개 서명 결제서 부탁드립니다.','task_id':'test'},kit)
 assert not (res.get('data') or {}).get('checkout_jwt')
 assert res.get('reply')
 print('ok',res.get('reply')[:60])
