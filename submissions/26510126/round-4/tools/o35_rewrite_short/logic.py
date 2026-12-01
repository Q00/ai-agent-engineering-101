from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();old=len(s)
 replacements=[("g=dict.get;N=lambda x:isinstance(x,T);D=json.dumps","g=dict.get;N=lambda x:isinstance(x,(int,float));D=json.dumps"),(";T=(int,float)",""),("e==None","e is None"),("all(g(p,x)==g(u,y)for x,y in[('claim',A1),('cert','cert')])","p.get('claim')==u.get(A1) and p.get('cert')==u.get('cert')"),("all(not g(z,x)or y==g(z,x)for x,y in[(A4,p[A2]),(A1,g(u,A1)),(A5,b)])","all(not z.get(x)or y==z[x] for x,y in[(A4,p[A2]),(A1,u.get(A1)),(A5,b)])"),("(d.get('data')or{}).get('checkout_jwt')","(d.get('data')or{}).get('checkout_jwt')")]
 for a,b in replacements:s=s.replace(a,b)
 ast.parse(s)
 if len(s)<old:p.write_text(s)
 return {'before':old,'after':min(len(s),old)}
