from pathlib import Path
import ast
def run(args,kit):
 if kit.testing:return {'testing':True}
 p=Path('test_handler_choice_test.py');s=p.read_text();n=len(s)
 s=s.replace('g(d,Y[15],{})','(g(d,Y[15])or{})')
 s=s.replace('D=json.dumps','D=json.dumps;E64=base64.urlsafe_b64encode;D64=base64.urlsafe_b64decode').replace('base64.urlsafe_b64encode(D(y)','E64(D(y)').replace('base64.urlsafe_b64decode(h.split','D64(h.split')
 s=s.replace("import json,time,base64,math,importlib.util,httpx","import json,time,base64,math,importlib.util,httpx")
 ast.parse(s);p.write_text(s);return {'before':n,'after':len(s)}