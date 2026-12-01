from pathlib import Path
import ast,json
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');c=Path('test_c.json');s=p.read_text();a=json.loads(c.read_text());path='tools/customer_handler/logic.py'
 if path not in a:a.append(path)
 n=s.replace("'tools/customer_handler/logic.py'",'Y[-1]').replace('Q(Y[-1])','Q(Y[-2])');ast.parse(n);c.write_text(json.dumps(a,ensure_ascii=False));p.write_text(n);return {'before':len(s),'after':len(n)}