from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o35_tight_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('x=1\n')
 s=p.read_text();before=len(s)
 s=s.replace('p.get(A2)','p[A2]').replace('isinstance(e,T)','type(e)in T ').replace('isinstance(c,T)','type(c)in T ')
 ast.parse(s);p.write_text(s);return {'before':before,'after':len(s)}