from pathlib import Path
import ast,json
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');c=Path('test_c.json');s=p.read_text();a=json.loads(c.read_text());path='logs/talk.jsonl'
 if path not in a:a.append(path)
 n=s.replace("Q('logs/talk.jsonl')",'Q(Y[-1])');ast.parse(n);c.write_text(json.dumps(a,ensure_ascii=False));p.write_text(n);return {'before':len(s),'after':len(n)}