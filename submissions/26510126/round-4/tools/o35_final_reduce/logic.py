from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();old=s
 s=s.replace("J=json.loads;Q=Path;M=time.monotonic;","J=json.loads;Q=Path;M=time.monotonic;")
 s=s.replace("p.get(A5,0)","g(p,A5,0)").replace("u.get('name','')","g(u,'name','')").replace("d.get(A6,'')","g(d,A6,'')").replace("p.get('id')","g(p,'id')").replace("z.get(k,[])","g(z,k,[])").replace("z.get('not_name',[])","g(z,'not_name',[])")
 s=s.replace("a=[a]if type(a)==str else a","a=[a]if type(a)is str else a").replace("e==None","e is None")
 ast.parse(s);p.write_text(s);return {'before':len(old),'after':len(s)}