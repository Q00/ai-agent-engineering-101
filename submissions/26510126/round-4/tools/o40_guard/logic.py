from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a='and urgent*99>21000:price=urgent';assert s.count(a)==2;s=s.replace(a,'and urgent*99>21000:price=max(urgent,math.ceil((c+210)/.99))');a="unsafe=bool(re.search(";assert s.count(a)==1;s=s.replace(a,"unsafe=bool(re.search(r'중복\\s*결제.{0,15}(?:이력|확인)',t) or re.search(");ast.parse(s);p.write_text(s);return {'length':len(s)}