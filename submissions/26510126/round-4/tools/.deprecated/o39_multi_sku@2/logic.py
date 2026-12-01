from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a='if bool(matches):';b='if len({u.get("sku") for u in matches})==1:'
 if s.count(a)!=1:raise ValueError('anchor')
 s=s.replace(a,b);ast.parse(s)
 if not kit.testing:p.write_text(s)
 return {'restored':True}
