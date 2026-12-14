import json, os
import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    def get(path):
        r=httpx.get(base+path,timeout=15); r.raise_for_status(); return r.json()
    ledger=get('/api/ledger?after=-300')
    village=get('/api/village')
    talks=get('/api/talks?limit=30')
    def rows(x):
        if isinstance(x,list): return x
        if isinstance(x,dict):
            for k in ('entries','items','ledger','talks','people','villagers','data'):
                if isinstance(x.get(k),list): return x[k]
        return []
    path=os.path.join(os.getcwd(),'customer_profiles.json')
    profiles={}
    if os.path.exists(path):
        try: profiles=json.load(open(path,encoding='utf-8'))
        except Exception: profiles={}
    if not isinstance(profiles,dict): profiles={}
    for row in rows(ledger):
        name=row.get('buyer') or row.get('customer') or row.get('buyer_name')
        if not name: continue
        p=profiles.setdefault(name,{'purchases':[],'thoughts':[]})
        p.setdefault('purchases',[]).append({k:row.get(k) for k in ('sku','item','grade','qty','price','ts','timestamp') if row.get(k) is not None})
        p['purchases']=p['purchases'][-100:]
    for row in rows(village)+rows(talks):
        name=row.get('name') or row.get('customer') or row.get('buyer')
        thought=row.get('thinking') or row.get('text') or row.get('message')
        if name and thought:
            p=profiles.setdefault(name,{'purchases':[],'thoughts':[]}); p.setdefault('thoughts',[]).append(str(thought)); p['thoughts']=p['thoughts'][-20:]
    with open(path,'w',encoding='utf-8') as f: json.dump(profiles,f,ensure_ascii=False)
    return {'ok':True,'profiles':len(profiles),'ledger_rows':len(rows(ledger)),'talk_rows':len(rows(talks))}