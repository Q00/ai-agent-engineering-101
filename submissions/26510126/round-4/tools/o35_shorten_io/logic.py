from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();n=len(s)
 s=s.replace("q=lambda p:json.loads(Path(p).read_text());g=dict.get;N=lambda x:isinstance(x,T)","q=lambda p:json.loads(Path(p).read_text());g=dict.get;N=lambda x:isinstance(x,T);D=json.dumps")
 s=s.replace('json.dumps(o)','D(o)').replace('json.dumps(y)','D(y)')
 s=s.replace("for h,o in[('test_handler_inventory.json',I),('test_prices.json',P),(A0,L)]:Path(h).write_text(D(o))","for h,o in zip(('test_handler_inventory.json','test_prices.json',A0),(I,P,L)):Path(h).write_text(D(o))")
 ast.parse(s)
 if not kit.testing:p.write_text(s)
 return {'before':n,'after':len(s)}