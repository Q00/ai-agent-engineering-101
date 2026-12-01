from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); a=s.index('  prefix=re.split('); b=s.index('  clean=re.sub(',a)
 x='''  asked=[]
  for u in units:
   name=u.get('name','')
   for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',name):
    if len(w)>=2 and w in t and w not in {'등급','국내산','냉장','냉동','상품','재고','신선','프리미엄'} and w not in asked:asked.append(w)
  def multi_info():
   lines=[]
   for q in asked:
    found=[u for u in units if q in u.get('name','') and info(u)]
    if found:lines.append(q+' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)))
   return '\\n'.join(lines)
'''
 s=s[:a]+x+s[b:];ast.parse(s);Path('test_s54_info_guard.py' if kit.testing else str(p)).write_text(s);return {'ok':True,'length':len(s)}
