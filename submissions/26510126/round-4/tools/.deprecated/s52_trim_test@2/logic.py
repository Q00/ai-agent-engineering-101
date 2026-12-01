from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();n=len(s)
 for old,new in [(";g=dict.get;N=", ";g=dict.get;b64=base64.urlsafe_b64decode;N="),("base64.urlsafe_b64decode(h.split", "b64(h.split"),(";T=(int,float)",";T=int,float"),("E[Y[8]].get(str(i),{})","g(E[Y[8]],str(i),{})"),("and not(g(d,Y[15])or{}).get(Z0)","and not g(g(d,Y[15])or{},Z0)"),("g(P,Y[12],{}).get(l)","g(g(P,Y[12],{}),l)"),("g(j,l,[None])[0]","g(j,l,[0])[0]"),("float(r[Y[13]])","float(r[Y[13]])")]:s=s.replace(old,new)
 ast.parse(s);p.write_text(s);return {'before':n,'after':len(s)}