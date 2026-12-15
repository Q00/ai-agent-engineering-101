import json, os

def run(args, kit):
    path='logs/talk.jsonl'
    rows=[]
    if not os.path.exists(path): return {'exists':False,'rows':[]}
    with open(path,encoding='utf-8') as f:
        for line in f:
            try: rows.append(json.loads(line))
            except Exception: rows.append({'raw':line.rstrip()})
    n=int(args.get('limit',100))
    return {'exists':True,'count':len(rows),'rows':rows[-n:]}
