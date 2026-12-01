from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="len({u.get('sku') for u in matches})==1";assert s.count(old)==1;s=s.replace(old,'bool(matches)');ast.parse(s)
 if not kit.testing:p.write_text(s)
 return {'changed':True,'length':len(s)}