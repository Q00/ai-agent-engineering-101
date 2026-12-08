import json
from pathlib import Path
def run(args,kit):
 p=Path('card.json'); c=json.loads(p.read_text()); c['description']=c.get('description','').replace('한계란 20구 C 4,050(12/1 15:47); ','')
 for s in c.get('skills',[]):
  if s.get('id')=='fresh_food':
   s['description']=s.get('description','').replace('취나물, 20구 계란, 40구 계란, 총각김치','취나물, 40구 계란, 총각김치')
   s['tags']=[x for x in s.get('tags',[]) if x!='20구']
 p.write_text(json.dumps(c,ensure_ascii=False,indent=2)); return {'ok':True,'description':c['description']}
