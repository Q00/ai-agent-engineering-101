from pathlib import Path
import json,re
def run(args,kit):
 logic=Path('tools/customer_handler/logic.py').read_text(encoding='utf-8'); test=Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
 assert logic.count('0<expiry-now<5400')==1
 logic=logic.replace('0<expiry-now<5400','0<expiry-now<43200')
 marker=" msg=' / '.join(info(u) for u in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주시면 재고와 가격을 확인하겠습니다.'"
 assert marker in logic
 insert=""" named.sort(key=lambda u: (urgent_price(u) is None, u.get('expires_at') or float('inf')))
 alternatives=[]
 if not named and not re.search(r'대체.{0,8}(?:싫|거절|불가|않|말|없)|대안.{0,8}(?:싫|거절|불가|않|말|없)',text):
  try:
   catalog=json.loads(open('catalog.json',encoding='utf-8').read()); catalog=catalog.get('items',catalog.get('products',[])) if isinstance(catalog,dict) else catalog
   targets=[c for c in catalog if isinstance(c,dict) and (c.get('sku') in requested or (len(norm(c.get('name','')))>=8 and norm(c.get('name','')) in compact))]
   categories={c.get('category') for c in targets if c.get('category')}
   alternatives=[u for u in units if u.get('category') in categories and not any(x in str(u.get('name','')) for x in excluded)]
   alternatives.sort(key=lambda u:(urgent_price(u) is None,u.get('expires_at') or float('inf')))
  except Exception:pass
"""
 logic=logic.replace(marker,insert+marker+"\n if alternatives:msg='요청 상품은 재고가 없습니다. 같은 종류 대안: '+' / '.join(info(u) for u in alternatives[:5])+'. 대안은 결제서를 보내지 않습니다.'")
 test=test.replace('0<remaining<5400','0<remaining<43200')
 compile(logic,'candidate','exec');compile(test,'test','exec')
 if not kit.testing:
  Path('test_handler_choice_logic.py').write_text(logic,encoding='utf-8');Path('test_handler_choice_test.py').write_text(test,encoding='utf-8')
 return {'ok':True,'written':not kit.testing}
