import hashlib, json, runpy
from pathlib import Path

DIGEST='6194cfadc1e0d9b496c3fc36d8fff97c5ecebfa1e5eda1b1f9cf0f845b830eb6'

def candidates(rows,now):
    return {u['sku'] for u in rows if u.get('status','stock')=='stock'
        and (u.get('kind')=='goods' or (u.get('kind')=='food'
        and type(u.get('expires_at')) in (int,float) and 0<u['expires_at']-now<=21600))}

def live_candidates(root,now):
    path=Path(root)/'stock.json'
    try:
        if now-path.stat().st_mtime>300:return set()
        units=json.loads(path.read_bytes())['units_by_sku']
        return candidates([u for group in units.values() for u in group],now)
    except (OSError,KeyError,ValueError,TypeError):
        return set()

def scope(facts,allowed):
    return {**facts,'rank_delta':0,'inventory':[i for i in facts.get('inventory',[]) if i.get('sku') in allowed]}

def old():
    p=Path('tools/.deprecated/market_policy_r10@1/logic.py')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved policy predecessor')
    return runpy.run_path(str(p))

def fees(*a,**kw):
    return old()['fees'](*a,**kw)

def dumping(root,now,facts):
    return old()['dumping'](root,now,scope(facts,live_candidates(root,now)))

def run(args,kit):
    now=args['now']
    return {'fees':fees('state',now,args.get('chain')),
            'owner_proposals':dumping('state',now,args.get('facts') or {})}
