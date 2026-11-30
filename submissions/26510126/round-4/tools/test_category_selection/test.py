def test(run,kit):
 import importlib.util,json,httpx,base64
 from pathlib import Path
 from unittest.mock import patch
 spec=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py'); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 resp=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);resp.raise_for_status()
 Path('test_handler_inventory.json').write_text(json.dumps(resp.json()))
 Path('test_prices.json').write_text(Path('prices.json').read_text())
 Path('test_checkout_locks.json').write_text(Path('checkout_locks.json').read_text())
 with patch.object(httpx,'get',return_value=resp):
  a=m.run({'text':'사탕 재고의 이름과 가격을 알려주세요.','task_id':'test-category'},kit)
  b=m.run({'text':'마요라 코피코 커피맛 캔디 사탕 150g x 3개 G5719481c 구매할게요. 서명 결제서 주세요.','task_id':'test-choice'},kit)
 print('안내:',a.get('reply'),'선택:',b.get('reply'))
 assert not (a.get('data') or {}).get('checkout_jwt')
 tok=(b.get('data') or {}).get('checkout_jwt');assert tok, '선택 후 결제서 없음'
 part=tok.split('.')[1]; payload=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)));assert payload['item']=='G5719481c'
