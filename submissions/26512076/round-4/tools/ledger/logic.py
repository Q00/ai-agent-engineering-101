import json,os,datetime

def run(args,kit):
    path='transactions.jsonl'; op=args.get('op')
    if op=='add':
        e=dict(args['event']); assert isinstance(e.get('id'),str) and e['id'] and isinstance(e.get('type'),str) and e['type']; e['recorded_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        old=[]
        if os.path.exists(path):
            with open(path,encoding='utf-8') as f: old=[json.loads(x) for x in f if x.strip()]
        if any(x.get('id')==e['id'] for x in old): return {'added':False,'reason':'duplicate_event_id'}
        if not kit.testing:
            with open(path,'a',encoding='utf-8') as f: f.write(json.dumps(e,ensure_ascii=True)+'\n')
        return {'added':True,'event':e}
    if op=='list':
        if not os.path.exists(path): return []
        with open(path,encoding='utf-8') as f: rows=[json.loads(x) for x in f if x.strip()]
        return [x for x in rows if all(x.get(k)==v for k,v in args.get('filter',{}).items())]
    raise ValueError('unknown op')
