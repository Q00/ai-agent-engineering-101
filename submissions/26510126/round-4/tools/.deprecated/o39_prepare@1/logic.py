from pathlib import Path
import ast
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text();s=s.replace('|안팎)|증명서',')|증명서',1)
 s=s.replace("matches=[u for u in units if named(u) and", "matches=[u for u in units if (named(u) or u in generic_match) and",1)
 s=s.replace("   if len({u.get('sku') for u in matches})==1:","   if matches and (len({u.get('sku') for u in matches})==1 or len(positive)==1 and all(positive[0] in u.get('name','') for u in matches)):",1)
 ast.parse(s);p='test_o39_prepare.txt' if kit.testing else 'test_handler_choice_logic.py';Path(p).write_text(s);return {'ok':True,'length':len(s)}