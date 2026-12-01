from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o35_short_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('x=1\n')
 s=p.read_text();n=len(s)
 a="(not z.get(A4)or p.get(A2)==z[A4])and all(all(x in v for x in z.get(k,[]))for k,v in[('name',n),(A6,w)])and all(x not in n for x in z.get('not_name',[]))and(not z.get('missing')or'없'in w or'확인되지 않'in w)and all(not z.get(x)or y==z[x]for x,y in[(A1,u.get(A1)),(A5,price)])"
 b="(all(not z.get(x)or y==z[x]for x,y in[(A4,p.get(A2)),(A1,u.get(A1)),(A5,price)])and all(x in n for x in z.get('name',[]))and all(x in w for x in z.get(A6,[]))and all(x not in n for x in z.get('not_name',[]))and(not z.get('missing')or'없'in w or'확인되지 않'in w))"
 s=s.replace(a,b);ast.parse(s);p.write_text(s);return {'before':n,'after':len(s)}