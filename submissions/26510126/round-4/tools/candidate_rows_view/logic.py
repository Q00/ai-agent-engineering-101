import json
from pathlib import Path

def run(args,kit):
 data=json.loads(Path('test_compare_signing.json').read_text(encoding='utf-8'))
 rows=data.get('rows',[]) if isinstance(data,dict) else data
 found=[]
 for row in rows:
  result=row.get('candidate',{}); p=result.get('payload')
  if p: found.append({'index':row['index'],'text':row['text'],'label':row.get('label'),'item':p['item'],'unit':p['unit'],'grade':p['claim'],'price':p['price'],'reply':result.get('reply')})
 offset=int(args.get('offset',0)); limit=int(args.get('limit',3))
 return {'total':len(found),'rows':found[offset:offset+limit]}
