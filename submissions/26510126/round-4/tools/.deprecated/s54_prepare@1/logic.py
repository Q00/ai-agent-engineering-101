from pathlib import Path
import ast
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 s=s.replace('  clean=re.sub(','''  # Match explicit inventory product words, never arbitrary customer words.\n  stop={'국내산','냉장','냉동','신선','판매','상품','재고','기획','등급','프리미엄','대용량','소량','일반','가족','신선한'}\n  def explicit(u):\n   name=u.get('name',''); sku=u.get('sku','')\n   if sku and sku.lower() in t.lower():return True\n   ws=[x for x in re.findall(r'[가-힣]{2,}',name) if x not in stop]\n   return any(len(x)>=2 and x in t for x in ws)\n  named_units=[u for u in units if explicit(u)]\n  asked=[q for q in asked if any(q in u.get('name','') for u in units) or q in ('치약','세탁세제')]\n  clean=re.sub(''',1)
 s=s.replace("if re.search(r\"결제서\",t) and re.search(r\"보내|발급|부탁\",t)","if re.search(r\"결제서\",t) and re.search(r\"보내|발급|부탁|결제서도\",t)",1)
 s=s.replace("return bool(name and (bool(re.search", "return bool(explicit(u) or name and (bool(re.search",1)
 s=s.replace("terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); terms += (['계란','달걀'] if re.search(r'생계란|계란|달걀',t) else []); lines=[info(u) for u in units if any(w in u.get('name','') or w in u.get('category','') for w in terms)]", "lines=[info(u) for u in named_units]",1)
 ast.parse(s)
 Path('test_s54_prepare.txt' if kit.testing else 'test_handler_choice_logic.py').write_text(s)
 return {'bytes':len(s)}