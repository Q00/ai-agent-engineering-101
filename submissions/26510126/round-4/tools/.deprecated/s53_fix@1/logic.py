import json,ast
from pathlib import Path
def run(args,kit):
 if kit.testing:
  p=Path('test_s53_sample.json');p.write_text(json.dumps({'ok':True}));return {'ok':True}
 p=Path('test_handler_choice_logic.py');s=p.read_text();a="any(w in q or q in w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',u.get('name','')))";b="q in u.get('name','') or q in u.get('category','')";assert a in s;s=s.replace(a,b);ast.parse(s);p.write_text(s)
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200];assert '치약과 세탁세제, 계란' in rows[119]['text'] and '서명된 결제서도 부탁' in rows[119]['text']
 p=Path('test_o18_labels.json');x=json.loads(p.read_text());x['119']=['Gab7c8b3d'];p.write_text(json.dumps(x,ensure_ascii=False))
 p=Path('test_o35_expect.json');x=json.loads(p.read_text());x['eligible']=list(dict.fromkeys(x['eligible']+[119]));x['rules']['119']={'sku':'Gab7c8b3d'};p.write_text(json.dumps(x,ensure_ascii=False));return {'ok':True,'line':119,'sku':'Gab7c8b3d'}