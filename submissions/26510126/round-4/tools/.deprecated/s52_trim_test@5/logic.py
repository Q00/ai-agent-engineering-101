from pathlib import Path
import ast
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');s=p.read_text();n=s.replace("(g(d,Y[15],{})or{}).get(Z0)","g(g(d,Y[15])or{},Z0)").replace("(g(d,Y[15],{}) or {}).get(Z0)","g(g(d,Y[15])or{},Z0)").replace("(g(d,Y[15],{})).get(Z0)","g(g(d,Y[15])or{},Z0)").replace("(g(d,Y[15],{}) or {}).get(Z0)","g(g(d,Y[15])or{},Z0)");ast.parse(n);p.write_text(n);return {'before':len(s),'after':len(n)}