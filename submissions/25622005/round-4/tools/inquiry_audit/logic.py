import json, os, re
from collections import Counter

def run(args, kit):
    lines=int(args.get('lines') or 200)
    needle=str(args.get('contains') or '').lower()
    records=[]
    path='logs/talk.jsonl'
    if os.path.exists(path):
        with open(path,encoding='utf-8') as f:
            raw=f.readlines()[-lines:]
        for ln in raw:
            try:
                r=json.loads(ln)
                if needle and needle not in json.dumps(r,ensure_ascii=False).lower(): continue
                records.append(r)
            except: pass
    out=[]
    for r in records[-30:]:
        out.append({k:r.get(k) for k in ('ts','from','text','reply','by','task_id','data') if k in r})
    return {'ok':True,'matches':len(records),'records':out}
