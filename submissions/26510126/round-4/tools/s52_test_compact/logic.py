from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_s52_compact.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('x = 1\n')
 s=p.read_text();old=len(s)
 s=s.replace("if x.strip()and float((y:=J(x)).get(Y[13],0))>=1795867200","if x.strip()and float((y:=J(x)).get(Y[13],0))>=1795867200")
 s=s.replace(";a0=lambda t:{'text':t,'task_id':'x'}",";a0=lambda t:dict(text=t,task_id='x')")
 s=s.replace("r.raise_for_status();I=r.json()","I=r.json()") if False else s
 s=s.replace("and all(g(p,x)==g(u,y)for x,y in[(Y[17],A1),(Y[4],Y[4])])","and g(p,Y[17])==g(u,A1)and g(p,Y[4])==g(u,Y[4])")
 s=s.replace("all(not g(z,x)or y==g(z,x)for x,y in[(A4,p[A2]),(A1,g(u,A1)),(A5,b)])","all(not g(z,x)or y==z[x]for x,y in[(A4,p[A2]),(A1,g(u,A1)),(A5,b)])")
 s=s.replace("if not h:assert j==L;continue","if not h:assert j==L;continue")
 ast.parse(s);p.write_text(s);return {'before':old,'after':len(s)}
