from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_trim_more3.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("def t():\n v=v and(all(x for x in (1,2))and(not g(z,Y[9])or'없'in w or'확인되지 않'in w))and(not g(z,A3)or True)\n")
 s=p.read_text();s=s.replace('v=v and(all(','v=v and all(').replace("and(not g(z,Y[9])or'없'in w or'확인되지 않'in w))and(not g(z,A3)","and(not g(z,Y[9])or'없'in w or'확인되지 않'in w)and(not g(z,A3)");ast.parse(s);p.write_text(s);return {'length':len(s)}