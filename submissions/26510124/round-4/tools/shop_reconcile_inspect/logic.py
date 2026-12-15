import json
from pathlib import Path

def run(args,kit):
 base=Path('state/shop'); name=args.get('file')
 if not name:
  return {'files':[str(p.relative_to(base)) for p in sorted(base.rglob('*.json')) if p.is_file()] if base.exists() else []}
 p=Path(name)
 if p.is_absolute() or '..' in p.parts or p.suffix!='.json': return {'error':'invalid path'}
 try:
  x=json.loads((base/p).read_text())
  if isinstance(x,dict) and name=='evidence_raw.json':
   return {'observed_at':x.get('observed_at'),'reconciliation':x.get('reconciliation'),'keys':list(x.keys()),'raw_keys':list((x.get('raw') or {}).keys())}
  offset=max(0,int(args.get('offset',0))); limit=min(30,max(1,int(args.get('limit',5))))
  if isinstance(x,dict):
   items=list(x.items());return {'total':len(items),'offset':offset,'items':dict(items[offset:offset+limit])}
  if isinstance(x,list): return {'total':len(x),'offset':offset,'items':x[offset:offset+limit]}
  return {'value':x}
 except Exception as e:return {'error':str(e)}
