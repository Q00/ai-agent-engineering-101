import json, os
import httpx

def run(args, kit):
    base=kit.market.rstrip('/'); profiles={}
    try: profiles=json.load(open('customer_profiles.json',encoding='utf-8'))
    except Exception: pass
    with httpx.Client(timeout=12) as c:
        ledger=c.get(base+'/api/ledger?after=-300').json()
        village=c.get(base+'/api/village').json()
        talks=c.get(base+'/api/talks?limit=100').json()
    rows=ledger.get('entries',ledger.get('items',[])) if isinstance(ledger,dict) else ledger
    for e in rows if isinstance(rows,list) else []:
        if not isinstance(e,dict): continue
        d=e.get('data') or {}; name=d.get('buyer') or e.get('buyer') or d.get('customer')
        if not name: continue
        p=profiles.setdefault(str(name),{'purchases':[],'preferences':{},'recent_thought':''})
        if (e.get('kind') or e.get('type'))=='settle':
            item=d.get('name') or d.get('sku') or e.get('sku')
            if item: p['purchases']=(p.get('purchases',[])+[item])[-30:]
    try:
        for line in open('logs/talk.jsonl',encoding='utf-8'):
            x=json.loads(line); n=x.get('from') or x.get('customer'); t=x.get('text','')
            if n and t: profiles.setdefault(str(n),{'purchases':[],'preferences':{}})['recent_thought']=t[-300:]
    except Exception: pass
    people=village.get('households',village.get('people',[])) if isinstance(village,dict) else []
    for x in people if isinstance(people,list) else []:
        n=x.get('name');
        if n: profiles.setdefault(str(n),{'purchases':[],'preferences':{}})['recent_thought']=x.get('thinking','')[:300]
    for x in talks.get('talks',talks.get('items',[])) if isinstance(talks,dict) else []:
        n=x.get('buyer') or x.get('customer')
        if n: profiles.setdefault(str(n),{'purchases':[],'preferences':{}})['last_market_talk']=x.get('text','')[:200]
    with open('customer_profiles.json','w',encoding='utf-8') as f: json.dump(profiles,f,ensure_ascii=False)
    return {'ok':True,'profiles':len(profiles),'ledger_rows':len(rows) if isinstance(rows,list) else 0}
