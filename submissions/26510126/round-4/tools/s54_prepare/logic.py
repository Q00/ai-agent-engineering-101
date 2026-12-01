from pathlib import Path
import ast
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 s=s.replace("return bool(name and (bool(re.search", "return bool(u.get('sku','') and u.get('sku') in t or name and (bool(re.search",1)
 a=s.index('  prefix=re.split('); b=s.index('  clean=re.sub(',a)
 s=s[:a]+'''  asked=[]
  def multi_info():return ''
'''+s[b:]
 a=s.index('  if asked:lines=[multi_info()]');b=s.index("  return {'reply':'조건을 확인해 주세요.",a)
 s=s[:a]+'''  terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t)
  stop={'등급','재고','상품','상품명','가격','기한','수량','상태','소량','소포장','아내','가족','정도','가능','확인','서명','결제서','안내','국내산','냉장','냉동','실제','조건','크레딧','판매','있는지'}
  terms=[w for w in terms if w not in stop and not re.fullmatch(r'\\d+[a-zA-Z]*',w)]
  exactsku=re.findall(r'G[0-9a-fA-F]{8}',t)
  if exactsku: lines=[info(u) for u in units if u.get('sku') in exactsku]
  else: lines=[info(u) for u in units if any((w in u.get('name','') or u.get('name','') and any(len(n)>=2 and (w==n or w.startswith(n)) for n in re.findall(r'[가-힣]{2,}',u.get('name','')))) for w in terms)]
  lines=[x for x in lines if x][:8]
'''+s[b:]
 ast.parse(s);Path('test_s54_prepare.txt' if kit.testing else 'test_handler_choice_logic.py').write_text(s);return {'bytes':len(s)}