from pathlib import Path
import ast,json
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');c=Path('test_c.json');s=p.read_text();a=json.loads(c.read_text());n=s
 for value in ['/api/inventory','생선 재고 있나요?','가자미']:
  if value not in a:a.append(value)
  n=n.replace(repr(value),'Y['+str(a.index(value)-15)+']')
 ast.parse(n);c.write_text(json.dumps(a,ensure_ascii=False));p.write_text(n);return {'before':len(s),'after':len(n)}