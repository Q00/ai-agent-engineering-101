from pathlib import Path
import json,ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');c=Path('test_o35_config.json');s=p.read_text();a=json.loads(c.read_text());keys=['unit','expires_at','cost','name','cert','kind','goods','eligible','rules','missing','age','not_name','_urgent_units','ts','text','data','id','claim','held']
 if len(a)==15:
  a+=keys;s=s.replace('Z0,A0,A1,A2,A3,A4,A5,A6,*X=', 'Z0,A0,A1,A2,A3,A4,A5,A6,*X=');s=s.replace(' J=json.loads;', ' Y=X[7:];X=X[:7]\n J=json.loads;')
  for i,k in enumerate(keys):s=s.replace(repr(k),'Y['+str(i)+']')
  ast.parse(s);c.write_text(json.dumps(a));p.write_text(s)
 return {'length':len(s)}