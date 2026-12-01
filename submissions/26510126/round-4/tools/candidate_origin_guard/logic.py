from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_origin_guard.py' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();needle="units=[u for u in inv.get('units',[]) if ";assert needle in s;s=s.replace(needle,needle+"all(w in u.get('name','') for w in re.findall(r'경북|경남|전남|전북|충남|충북|제주|강원|부사|홍로|아오리',t)) and ",1);ast.parse(s);p.write_text(s);return {'length':len(s)}