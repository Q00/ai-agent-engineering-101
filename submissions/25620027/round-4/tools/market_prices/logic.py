import runpy
import json, math, os, statistics, tempfile, time
from pathlib import Path
from urllib.parse import urlsplit
import httpx

def read(p):
    try:
        x=json.loads(p.read_text())
        return x if isinstance(x,dict) else {}
    except (OSError,ValueError): return {}

def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(x,f,ensure_ascii=False,allow_nan=False)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def num(x): return type(x) in (float,int) and math.isfinite(x)

def pricing(root,now,get,name,shop,balance):
    root=Path(root)
    get=sealed()['ledger_get'](get,root)
    items=read(root/'catalog_index.json').get('items',{})
    if isinstance(items,list): items={i['sku']:i for i in items if isinstance(i,dict) and isinstance(i.get('sku'),str)}
    if not isinstance(items,dict): items={}
    categories={s:i['category'] for s,i in items.items() if isinstance(i,dict) and isinstance(i.get('category'),str)}
    lists={s:i['list_price'] for s,i in items.items() if isinstance(i,dict) and num(i.get('list_price'))}
    values,cats,sums={}, {}, {}
    cursor=0; ok=False; error=None; incomplete_amounts=False
    def add(groups,k,g,t,a): groups.setdefault(k,{}).setdefault(g,[]).append((t,a))
    def summary(groups):
        return {k:{g:dict(median_credits=statistics.median(a for _,a in rs),samples=len(rs),from_ts=min(t for t,_ in rs),to_ts=max(t for t,_ in rs),source='/api/ledger') for g,rs in gs.items()} for k,gs in groups.items()}
    try:
        while True:
            page=get('/api/ledger?after='+str(cursor))
            if isinstance(page,dict): page=page.get('entries',page.get('events',page.get('ledger')))
            if not isinstance(page,list) or len(page)>500: raise ValueError('ledger page')
            for row in page:
                seq=row['seq']
                if type(seq) is not int or seq<=cursor: raise ValueError('ledger sequence')
                cursor=seq
                if row.get('kind')!='settle' or str(row.get('round','4')).lower() not in ('4','r4','round4'): continue
                d=row['data']
                if 'sealed' in d:
                    incomplete_amounts=True
                    continue
                a,s,g,who,u=(d[k] for k in ('amount','sku','grade','shop','unit')); t=row['ts']
                if not num(a) or a<0 or not num(t) or not all(isinstance(x,str) and x for x in (s,g,who)) or u is None: raise ValueError('settle shape')
                sums[who]=sums.get(who,0)+a
                if now-21600<=t<=now:
                    add(values,s,g,t,a)
                    if s in categories: add(cats,categories[s],g,t,a)
            if len(page)<500: break
        prices=dict(values=summary(values),by_category=summary(cats),categories=categories,list_prices=lists)
        save(root/'prices.json',prices); ok=True
    except Exception as e:
        error=type(e).__name__; prices=read(root/'prices.json')
    scores={}; own=None; basis=None; ranks_only=False
    try:
        board=get('/api/board?round=4'); ss=board.get('shops',[])
        ranks_only=board.get('ranks_only') is True
        if ranks_only:
            row=next((v for v in ss if v.get('name')==name or (shop and v.get('card')==shop)),{})
            rank=row.get('rank'); basis='official: /api/board?round=4 rank'
            prev=read(root/'market-ranking.json')
            delta=prev['rank']-rank if prev.get('basis')==basis and type(prev.get('rank')) is int and type(rank) is int else None
            r=dict(status='official' if rank else 'unranked',basis=basis,rank=rank,gap_to_first=None,gap_to_below=None,rank_delta=delta,wallet_balance=balance)
            save(root/'market-ranking.json',r)
            return dict(prices=prices,prices_updated=ok,ledger_error=error,ranking=r)
        if isinstance(ss,dict): ss=[dict(v,name=k) for k,v in ss.items() if isinstance(v,dict)]
        credits={s['name']:s['credits'] for s in ss if isinstance(s,dict) and isinstance(s.get('name'),str) and num(s.get('credits'))}
        for p in board['players']:
            if not isinstance(p,dict) or not (p.get('student') is True or p.get('is_student') is True or p.get('role')=='student' or p.get('kind')=='student'): continue
            player=p.get('player'); info=p.get('shop'); seller=info.get('name') if isinstance(info,dict) else None
            k=player or seller; c=p.get('credits'); c=c if num(c) else credits.get(seller)
            if not isinstance(k,str) or not k or k in scores or not num(c): raise ValueError('student credits')
            scores[k]=c
            if name in (player,seller) or (shop and shop in (player,seller)):
                if own is not None: raise ValueError('ambiguous identity')
                own=k
        if own in scores: basis='official: /api/board?round=4 credits'
    except Exception: pass
    if not ranks_only and basis is None and ok and not incomplete_amounts and num(balance) and balance>=0:
        own=shop or name; scores={k:v for k,v in sums.items() if k not in (name,shop)}; scores[own]=balance
        basis='estimate: authenticated own balance + other shops /api/ledger settle totals'
    r=dict(status='unverified',basis=basis,rank=None,gap_to_first=None,gap_to_below=None,rank_delta=None)
    if basis is not None:
        score=scores[own]; others=[v for k,v in scores.items() if k!=own]; rank=1+sum(v>score for v in others); below=[v for v in others if v<=score]
        prev=read(root/'market-ranking.json')
        delta=prev['rank']-rank if prev.get('basis')==basis and type(prev.get('rank')) is int else None
        r.update(status='official' if basis.startswith('official') else 'estimated',rank=rank,gap_to_first=max(scores.values())-score,gap_to_below=score-max(below) if below else None,rank_delta=delta)
        save(root/'market-ranking.json',r)
    return dict(prices=prices,prices_updated=ok,ledger_error=error,ranking=r)

def run(args,kit):
    base=kit.market.rstrip('/')
    if urlsplit(base).hostname!='market.ourolabs.ai': raise ValueError('market host')
    with httpx.Client(follow_redirects=False,trust_env=False,timeout=8) as client:
        def get(path):
            r=client.get(base+path); r.raise_for_status(); return r.json()
        return pricing('state',time.time(),get,kit.name,args.get('shop'),args.get('balance'))


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
