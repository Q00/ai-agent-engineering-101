from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a=s.index('  prefix=re.split(');b=s.index('  clean=re.sub(',a)
 x='''  vocab={'치약','세탁세제','세제','계란','달걀','생계란','사과','배추김치','김치','돼지고기','식빵','빵','가자미','생선','튀김소보로','두부','장갑','크래커'}
  for u in units:
   for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',u.get('name','')):
    if len(w)>=3 and w not in {'국내산','무항생제','프리미엄','상품','냉장','냉동'}:vocab.add(w)
  asked=[q for q in sorted(vocab,key=lambda q:(-len(q),q)) if q in t and not any(q!=z and q in z and z in t for z in vocab)]
  def multi_info():
   lines=[]
   for q in asked:
    term='계란' if q in ('생계란','달걀') else q
    found=[u for u in units if term in u.get('name','') and info(u)]
    lines.append(q+(' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)) if found else ' 판매 가능 재고 없음'))
   return '\\n'.join(lines)
'''
 s=s[:a]+x+s[b:];a=s.index('  terms=re.findall(',s.index('  clean=re.sub('));b=s.index("  return {'reply':'조건을 확인해 주세요.",a)
 s=s[:a]+'''  exactsku=re.findall(r'G[0-9a-fA-F]{8}',t)
  lines=[info(u) for u in units if u.get('sku') in exactsku] if exactsku else []
  lines=[x for x in lines if x][:8]
  if not exactsku and asked:lines=[multi_info()]
'''+s[b:];ast.parse(s);Path('test_s54_precise_info.py' if kit.testing else str(p)).write_text(s);return {'ok':True,'length':len(s)}