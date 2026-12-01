from pathlib import Path
import ast
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');s=p.read_text();n=s.replace('((g(d,Y[15])or{})).get(Z0)','g(g(d,Y[15])or{},Z0)').replace('g(u,Y[5])==Y[6]and e is None','e is None and g(u,Y[5])==Y[6]').replace("Q('logs/talk.jsonl')","Q('logs/talk.jsonl')");ast.parse(n);p.write_text(n);return {'before':len(s),'after':len(n)}