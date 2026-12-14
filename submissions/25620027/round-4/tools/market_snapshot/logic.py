import runpy
import os,json,re,hashlib,tempfile,time,httpx
from pathlib import Path
from datetime import datetime
D='/.well-known/agent-card.json'
CARDS=[D]+['/entities/'+x+D for x in ('orders','clearing','wholesale','forum','board','bank')]
O=CARDS[1]; F='/api/forum'
def epoch(x):
    if isinstance(x,bool): return None
    if isinstance(x,int): return x
    if isinstance(x,str):
        if x.isdigit(): return int(x)
        try:
            d=datetime.fromisoformat(x.replace('Z','+00:00'))
            if d.tzinfo: return int(d.timestamp())
        except (ValueError,OverflowError): pass

def close(o):
    r=o.get('round'); r=r if isinstance(r,dict) else {}
    for obj,keys in ((o,('round_closes_at','round_close_at','round_ends_at','R4_CLOSE_AT')),(r,('closes_at','ends_at','close_at'))):
        for k in keys:
            n=epoch(obj.get(k))
            if n is not None: return n
    for k in ('description','text','body'):
        m=re.search(r'(?:R4_CLOSE_AT\s*[:=]|\bround(?:\s+\d+)?\s+(?:closes|ends)\s+at)\s*(\d{10}\b|\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:\d\d))',str(o.get(k,'')),re.I)
        if m: return epoch(m[1])

def gap(o):
    m=re.search(r'a new one after\s+(\d+)\s*s\b',str(o.get('description','')),re.I)
    return int(m[1]) if m else None

def rows(o,*keys):
    if isinstance(o,list): return o
    for k in keys:
        if isinstance(o,dict) and isinstance(o.get(k),list): return o[k]
    raise ValueError('expected list')

def digest(o): return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def snapshot(root,now,get):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    def read(n,default):
        try: return json.loads((root/n).read_text(encoding='utf8'))
        except FileNotFoundError: return default
    def put(n,obj):
        fd,tmp=tempfile.mkstemp(dir=root)
        try:
            with os.fdopen(fd,'w',encoding='utf8') as f: json.dump(obj,f,ensure_ascii=False)
            os.replace(tmp,root/n)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    changes=[]; errors={}; saved=read('market-snapshot.json',{})
    def err(p,e): errors[p]=type(e).__name__+(' '+str(e.response.status_code) if isinstance(e,httpx.HTTPStatusError) else '')
    for p in CARDS:
        try:
            b=get(p)
            if not isinstance(b,dict): raise ValueError('expected card')
            h=digest(b); old=saved.get(p)
            if old and old['hash']!=h:
                a,z=gap(old['body']),gap(b)
                field,prior,new=('ORDER_GAP',a,z) if p==O and a!=z else ('hash',old['hash'][:12],h[:12])
                changes.append(dict(source=p,field=field,before=prior,after=new))
            saved[p]=dict(hash=h,body=b)
        except Exception as e: err(p,e)
    try:
        b=get(F); old=saved.get(F); prev=old or {}; seen=set(prev.get('seen',[])); notices=dict(prev.get('notices',{}))
        for post in rows(b,'posts','items','threads','entries'):
            if not isinstance(post,dict) or post.get('role')!='market' or post.get('id') is None: continue
            k=str(post['id'])
            if k in seen: continue
            seen.add(k); notices[k]=post
            if old is not None: changes.append(dict(source=F,field='notice',before=None,after=' '.join(str(post.get('text',post.get('body',''))).split())[:200],id=post['id']))
        saved[F]=dict(hash=digest(b),body=b,seen=sorted(seen),notices=notices)
    except Exception as e: err(F,e)
    put('market-snapshot.json',saved)
    n=source=None; notices=saved.get(F,{}).get('notices',{})
    candidates=[(F,notices[k]) for k in sorted(notices,key=lambda k:(int(k) if k.isdigit() else -1,k),reverse=True)]+[(p,saved.get(p,{}).get('body',{})) for p in CARDS]
    for p,obj in candidates:
        n=close(obj)
        if n is not None: source=p; break
    if n is None:
        r=read('round-override.json',{}); n=epoch(r.get('closes_at'))
        if n is None: n=epoch(r.get('R4_CLOSE_AT'))
        if n is not None: source='round-override.json'
    put('round.json',dict(closes_at=n,source=source))
    p='/api/catalog'
    try:
        items={}; names={}; categories={}
        for row in rows(get(p),'items','catalog'):
            sku=row['sku']; items[sku]=row; names[row['name']]=sku; categories.setdefault(row['category'],[]).append(sku)
        put('catalog_index.json',dict(items=items,names=names,categories=categories,aliases=read('catalog_index.json',{}).get('aliases',{})))
    except Exception as e: err(p,e)
    old=read('stock.json',{}); stock={k:old.get(k,d) for k,d in [('balance',None),('supply',{}),('units_by_sku',{})]}
    p='/api/inventory'
    try:
        b=get(p,auth=True); balance=b['balance']; assert type(balance) in (int,float); units={}
        for u in rows(b,'units'): units.setdefault(u['sku'],[]).append(u)
        stock.update(balance=balance,units_by_sku=units)
    except Exception as e: err(p,e)
    p='/api/restock'
    try:
        b=get(p)
        if not isinstance(b,dict) or not {'open','opens_at','closes_at'}<=b.keys(): raise ValueError('expected supply')
        stock['supply']=b
    except Exception as e: err(p,e)
    put('stock.json',stock)
    if not (root/'replies.json').exists(): put('replies.json',{'delivery':'수령 방법은 주문할 때 안내합니다.','alternative':'용도와 필요 기한을 알려주시면 대안을 확인하겠습니다.'})
    return dict(changes=changes,close_at=n,supply=stock['supply'],balance=stock['balance'],errors=errors)

def run(args,kit):
    base=kit.market.rstrip('/')
    deadline=time.monotonic()+25
    with httpx.Client(follow_redirects=False,trust_env=False) as client:
        def get(path,auth=False):
            if auth!=(path=='/api/inventory'): raise ValueError('invalid auth scope')
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError()
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=client.get(base+path,headers=headers,timeout=min(2.5,remaining)); r.raise_for_status()
            data=r.json()
            if path=='/api/inventory' and data.get('balance') is None:
                data=dict(data,balance=runpy.run_path('tools/market_coin/logic.py')['cash'](data,get,client.post,kit.address('shop')))
            return data
        return snapshot('state',int(time.time()),get)
