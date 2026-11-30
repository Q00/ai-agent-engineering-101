def test(run,kit):
 import importlib.util,json,httpx,base64
 from pathlib import Path
 spec=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py'); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 resp=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);resp.raise_for_status(); inv=resp.json()
 Path('test_handler_inventory.json').write_text(json.dumps(inv));Path('test_prices.json').write_text(Path('prices.json').read_text());Path('test_checkout_locks.json').write_text('{}')
 a=m.run({'text':'사탕 재고의 이름과 가격을 알려주세요.','task_id':'test-category'},kit)
 assert not (a.get('data') or {}).get('checkout_jwt')
 units=[u for u in inv['units'] if u.get('unit')=='u-3d64efc32e3d'];assert units
 inv['units']=units;Path('test_handler_inventory.json').write_text(json.dumps(inv));Path('test_checkout_locks.json').write_text('{}')
 c=m.run({'text':'Gab7c8b3d 결제서 부탁합니다','task_id':'test-urgent'},kit);tok=(c.get('data') or {}).get('checkout_jwt');assert tok,c
 p=json.loads(base64.urlsafe_b64decode(tok.split('.')[1]+'==='));assert p['unit']=='u-3d64efc32e3d' and p['price']==5000,p
 print('계란 할인 결제:',p['unit'],p['price'])
