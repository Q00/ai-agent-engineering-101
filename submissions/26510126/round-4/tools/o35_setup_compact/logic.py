from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();line="for h,o in zip(('test_handler_inventory.json','test_prices.json',A0),(I,P,L)):Path(h).write_text(D(o))";assert s.count(line)==2;s=s.replace(' with patch.object(httpx,\'get\',return_value=r):',' def F():\n  '+line+'\n with patch.object(httpx,\'get\',return_value=r):');s=s.replace('  '+line+'\n','  F()\n',1) if False else s
 start=s.index(' with patch.object');s=s[:start]+s[start:].replace(line,'F()');ast.parse(s);p.write_text(s);return {'length':len(s)}