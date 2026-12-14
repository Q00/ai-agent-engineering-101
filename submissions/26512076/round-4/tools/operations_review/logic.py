import json,os,httpx

def run(args,kit):
    if args.get('op')=='requests':
        if not os.path.exists('requests.jsonl'): return {'requests':[]}
        with open('requests.jsonl',encoding='utf-8') as f: return {'requests':[json.loads(x) for x in f if x.strip()][-100:]}
    if args.get('op')=='cards':
        out={}
        with httpx.Client(timeout=15) as c:
            for name in ['orders','clearing','wholesale','forum','board','bank','model']:
                r=c.get(kit.market.rstrip('/')+'/entities/'+name+'/.well-known/agent-card.json'); r.raise_for_status(); d=r.json()
                out[name]=[{'id':s.get('id'),'description':s.get('description'),'http':s.get('http')} for s in d.get('skills',[])]
        return json.dumps(out,ensure_ascii=True)
    raise ValueError('invalid op')
