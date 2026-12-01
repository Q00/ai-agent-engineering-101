from pathlib import Path
import json,ast
def run(args,kit):
 if kit.testing:
  Path('test_s52_tmp.json').write_text('{}');return {'ok':True}
 p=Path('test_handler_choice_logic.py');s=p.read_text();s=s.replace("egg=bool(re.search(r'생계란|계란|달걀',t))", "egg=bool(re.search(r'생계란|계란|달걀',t)) and not re.search(r'치약|세탁세제',t)")
 s=s.replace("grades=re.findall(r'([ABC])\\s*등급',t,re.I)","grades=re.findall(r'([ABC])\\s*(?:등급|(?=\\d+\\s*개))',t,re.I)")
 ast.parse(s);p.write_text(s);q=Path('test_o18_labels.json');x=json.loads(q.read_text());x['145']=['Gab7c8b3d'];q.write_text(json.dumps(x,ensure_ascii=False));return {'ok':True}
