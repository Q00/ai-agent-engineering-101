from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();old="a0=lambda t:dict(text=t,task_id='x');";assert s.count(old)==1;s=s.replace(old,'');s=s.replace("g(d,Y[15])or{}","g(d,Y[15],{})");s=s.replace("g(z,Y[9])or'없'in w or'확인되지 않'in w","g(z,Y[9])or'없'in w or'확인되지 않'in w");s=s.replace('isinstance(a,str)','type(a)==str');s=s.replace("float((y:=J(x)).get(Y[13],0))","float(g(y:=J(x),Y[13],0))");ast.parse(s);p.write_text(s);return {'length':len(s)}