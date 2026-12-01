from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o39_multi_copy.py' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();a=' and len({v.get("sku") for v in generic_match})==1';b='if len({u.get("sku") for u in matches})==1:';assert s.count(a)==1 and s.count(b)==1;s=s.replace(a,'').replace(b,'if matches:');ast.parse(s);p.write_text(s);return {'length':len(s)}
