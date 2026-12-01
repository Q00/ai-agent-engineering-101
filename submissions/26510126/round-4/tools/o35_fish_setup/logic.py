from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();a="  d=run({'text':'생선 재고 있나요?'";assert a in s;s=s.replace(a,"  for h,o in zip(('test_handler_inventory.json','test_prices.json',A0),(I,P,L)):Path(h).write_text(D(o))\n"+a);ast.parse(s);p.write_text(s);return {'length':len(s)}