from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();Path('test_o35_before_shrink.txt').write_text(s)
 for a,b in [("a=B.get(str(i),[]);a=[a]if isinstance(a,str)else a","a=B.get(str(i),[]);a=[a]if type(a)==str else a"),("not g(z,x)or y==z[x]","not g(z,x)or y==g(z,x)"),("j.get(l,[None])[0]==g(p,'id')","j.get(l,[None])[0]==p.get('id')"),("bool(u)and ","u and "),("l not in L and l not in H","l not in L and l not in H"),("e-m>=z[A3]*3600","e-m>=z[A3]*3600")]:s=s.replace(a,b)
 ast.parse(s);p.write_text(s);return {'length':len(s)}