import json
import httpx

def run(args, kit):
    path='customer_profiles.json'
    try: profiles=json.load(open(path,encoding='utf-8'))
    except Exception: profiles={}
    base=kit.market.rstrip('/')
    with httpx.Client(timeout=12) as c:
        ledger=c.get(base+'/api/ledger?after=-300').json()
        village=c.get(base+'/api/village').json()
        talks=c.get(base+'/api/talks?limit=100').json()
    rows=ledger.get('entries',ledger.get('items',[])) if isinstance(ledger,dict) else ledger
    def profile(name):
        return profiles.setdefault(str(name),{'purchases':[],'preferences':{},'purchase_count':0,'recent_thought':''})
    for e in rows if isinstance(rows,list) else []:
        d=e.get('data') or {}; name=d.get('buyer') or e.get('buyer') or d.get('customer')
        if not name or (e.get('kind') or e.get('type'))!='settle': continue
        p=profile(name); item=d.get('name') or d.get('sku') or e.get('sku')
        if item:
            p['purchases']=(p.get('purchases',[])+[item])[-30:]
            p['purchase_count']=p.get('purchase_count',0)+1
            p['preferences'][str(item)]=p.get('preferences',{}).get(str(item),0)+1
    try:
        for line in open('logs/talk.jsonl',encoding='utf-8'):
            x=json.loads(line); n=x.get('from') or x.get('customer')
            if n and x.get('text'): profile(n)['recent_thought']=x['text'][-300:]
    except Exception: pass
    people=village.get('households',village.get('people',[])) if isinstance(village,dict) else []
    for x in people if isinstance(people,list) else []:
        if x.get('name'): profile(x['name'])['recent_thought']=x.get('thinking','')[:300]
    items=talks.get('talks',talks.get('items',[])) if isinstance(talks,dict) else []
    for x in items if isinstance(items,list) else []:
        n=x.get('buyer') or x.get('customer')
        if n: profile(n)['last_market_talk']=x.get('text','')[:200]
    json.dump(profiles,open(path,'w',encoding='utf-8'),ensure_ascii=False)
    return {'ok':True,'profiles':len(profiles),'ledger_rows':len(rows) if isinstance(rows,list) else 0}
