from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o35_tight_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('x=1\n')
 s=p.read_text();before=len(s)
 s=s.replace("a=B.get(str(i),[]);a=[a]if isinstance(a,str)else a","a=B.get(str(i),[]);a=[a]if type(a)==str else a")
 s=s.replace("p.get(A2)","p[A2]")
 s=s.replace("isinstance(e,T)","type(e)in T").replace("isinstance(c,T)","type(c)in T")
 s=s.replace("isinstance(a,str)","type(a)==str")
 ast.parse(s);p.write_text(s);return {'before':before,'after':len(s)}