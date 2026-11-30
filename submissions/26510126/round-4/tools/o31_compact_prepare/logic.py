from pathlib import Path
import ast

def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(); old="  if not C and not R:\n   cats="; new="  if not C:\n   cats=";s=s.replace(old,new)
 s=s.replace("'음료':('음료','주스')}","'음료':('음료','주스'), '티슈':('티슈',), '면봉':('면봉',), '즉석조리식품':('즉석조리식품',), '육류':('가공육',)}")
 s=s.replace("opts=[u for u in inv.get('units',[]) if M and any(v in u.get('name','') for v in M)","opts=[u for u in available if M and any(v in (u.get('name','')+'>'+u.get('category','').split('>')[-1]) for v in M)")
 s=s.replace("   if opts:return {'reply':'보유 상품 안내입니다. 하나를 골라 주세요.\\n'+'\\n'.join(info(u) for u in opts[:12])+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}", "   R+= [u for u in opts if u not in R]")
 p.write_text(s)
 t=Path('test_handler_choice_test.py');z=t.read_text();tree=ast.parse(z); compact=ast.unparse(tree);assert ast.dump(ast.parse(compact),include_attributes=False)==ast.dump(tree,include_attributes=False)
 if len(compact.encode())<len(z.encode()):t.write_text(compact)
 return {'logic':len(s.encode()),'test':len(t.read_bytes()),'total':len(s.encode())+len(t.read_bytes())}
