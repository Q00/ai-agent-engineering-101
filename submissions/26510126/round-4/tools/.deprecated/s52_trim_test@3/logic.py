from pathlib import Path
import ast
def run(args,kit):
 if kit.testing:return {'testing':True}
 p=Path('test_handler_choice_test.py');s=p.read_text();n=len(s)
 for old,new in [('test_o35_config.json','test_c.json'),('logs/talk.jsonl','test_l.json')]:
  if old=='test_o35_config.json':Path(new).write_bytes(Path(old).read_bytes());s=s.replace(old,new)
 s=s.replace(";b64=base64.urlsafe_b64decode",'').replace('b64(h.split','base64.urlsafe_b64decode(h.split')
 s=s.replace("r.raise_for_status();I=r.json()","r.raise_for_status();I=r.json()")
 ast.parse(s);p.write_text(s);return {'before':n,'after':len(s)}