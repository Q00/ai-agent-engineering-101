import fcntl,json,runpy,time
from collections import Counter
from pathlib import Path
import httpx

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def save(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n');tmp.replace(path)

def shortlist(items,marker,parse,owner,sales):
    exact={s.casefold() for s in parse.get('skus',[])}
    is_code=marker.casefold() in exact
    return [u for u in items.values() if u.get('kind')=='food' and u.get('list_price',0)>=2500
            and u.get('shelf_hours',0)>=12
            and (u['sku'].casefold()==marker.casefold() if is_code else
                 any(w.get('label')==marker and parse['matches'](u,w) for w in parse.get('items',[])))
            and (u['sku'] in owner or sales[u['sku']]>=5)]

def inventory_sample(kit,root,now,c):
    def get(path,auth=None):
        r=c.get(path,headers=auth);r.raise_for_status();return r.json()
    w=get('/api/restock')
    if w['open'] or not 0<w['opens_at']-now<=1800:return None
    p=root/'preorder-public-counts.json';cache=read(p,{})
    if now-cache.get('ts',0)>90 or cache.get('slot')!=w['opens_at']:
        ledger=runpy.run_path('tools/supply_ledger/logic.py')['history']
        shop=runpy.run_path('tools/.deprecated/restock_directed@9/logic.py')['policy']
        rows=[r for b,_,_ in ledger(get,now-21600) for r in b]
        sold,net=shop(rows,kit,w['opens_at'])
        cache={'ts':now,'slot':w['opens_at'],'sales':dict(sold),'net_limit':net}
        save(p,cache)
    inv=get('/api/inventory',{'Authorization':'Bearer '+kit.token('shop')})
    if type(inv.get('balance')) is not int:return None
    stock=Counter(u['sku'] for u in inv['units'] if u.get('status','stock')=='stock')
    fees=get('/api/supply-prices')
    surge={x['sku'] for x in fees['surge'] if x['factor']>1}
    return cache,inv['balance']//20,stock,surge

def reserve(root,kit,marker,parsed,items,now):
    return None

def run(args,kit):
    return {'reservation':None}
