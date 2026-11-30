from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(); t=Path('tools/customer_handler/test.py').read_text()
 old="  for u in inv.get('units',[]):\n   if price(u) is not None and (u.get('sku') in t or any(w in u.get('name','') for w in W)):R.append(u)"
 new="  stop={'상품','재고','가격','등급','실제','기한','제품','구매','결제','결제서','가능','확인','보유','판매','서명','물건','품목','안내','있으면','주세요','부탁','국내산','신선','시간','상태','알려','있는','없는','어떤','얼마','살수','소포장','포장','수량','국산','가정용','소비기한'}\n  def stem(w):\n   for s in ('으로','에서','부터','까지','이나','거나','하고','이며','이라도','을','를','은','는','이','가','도','과','와','의','만'):\n    if w.endswith(s) and len(w)-len(s)>=2:return w[:-len(s)]\n   return w\n  words={stem(w) for w in W}; words={w for w in words if len(w)>=2 and w not in stop and not re.fullmatch(r'[0-9]+(?:kg|g|구|팩|입|봉|롤)?',w,re.I)}\n  for u in inv.get('units',[]):\n   name=u.get('name',''); names=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',name));\n   if price(u) is not None and (u.get('sku') in t or any(w in names for w in words)):R.append(u)"
 assert old in p
 Path('test_handler_choice_logic.py').write_text(p.replace(old,new)); Path('test_handler_choice_test.py').write_text(t)
 return {'prepared':True}
