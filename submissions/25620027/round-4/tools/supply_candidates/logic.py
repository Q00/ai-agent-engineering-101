import json, re, runpy, time
from pathlib import Path
import httpx

SKU=re.compile(r'G[0-9a-f]{8}',re.I)

def unique(skus):
    if not isinstance(skus,list) or not 1<=len(skus)<=20 or any(not SKU.fullmatch(str(x)) for x in skus):
        raise ValueError('skus must contain 1–20 catalog codes')
    result={}
    for sku in skus:result.setdefault(sku.casefold(),sku)
    return list(result.values())

def counts(skus,rows):
    index=dict.fromkeys((s.casefold() for s in skus),0)
    for row in rows:
        key=row['sku'].casefold()
        if key in index:index[key]+=1
    return {s:index[s.casefold()] for s in skus}

def default_skus():
    baseline=runpy.run_path('tools/restock_directed/logic.py')['ORDER']
    f=Path('state/owner-buy-list.json')
    owner=json.loads(f.read_bytes()) if f.is_file() else []
    return list(dict.fromkeys([*([v['sku'] for v in owner]),*baseline]))[:20]

def run(args,kit):
    skus=unique(args['skus'] if 'skus' in args else default_skus())
    with httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as client:
        response=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
        response.raise_for_status()
        now=time.time()
        active=runpy.run_path('tools/forum_post/logic.py')['active'](response.json(),now)
    return {'qty':counts(skus,active),'checked_at':int(now)}
