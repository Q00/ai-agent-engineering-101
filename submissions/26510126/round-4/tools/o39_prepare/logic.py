from pathlib import Path
import ast
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text();a='|안팎)|증명서';b=')|증명서';assert a in s;s=s.replace(a,b,1)
 a='matches=[u for u in units if named(u) and';b='matches=[u for u in units if (named(u) or u in generic_match and len({v.get("sku") for v in generic_match})==1) and';assert a in s;s=s.replace(a,b,1)
 ast.parse(s);p='test_o39_prepare.txt' if kit.testing else 'test_handler_choice_logic.py';Path(p).write_text(s);return {'ok':True,'length':len(s)}