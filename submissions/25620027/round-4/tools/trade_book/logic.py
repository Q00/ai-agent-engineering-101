import math
import base64, hashlib, json, re, runpy, sqlite3, time
from contextlib import closing
from pathlib import Path
import httpx

QUOTE=re.compile(r'\bG[0-9a-f]{8}\b',re.I)

MISSING=re.compile(r'(?:^|\n)([^\n]{1,35})은 지금 재고가 없습니다[.]')

def checkout_key(hex_value):
    return base64.urlsafe_b64encode(bytes.fromhex(hex_value)).decode().rstrip('=')

def process(rows,index,name,url):
    owned={name,url.rstrip('/')}
    for row in rows:
        d=row['data']
        if row['kind']=='join' and d.get('name')==name and d.get('role')=='shop' and d.get('url'):
            owned.add(d['url'].rstrip('/'))
    events=[]; waste=0
    for row in rows:
        d=row['data']
        if str(d.get('shop') or '').rstrip('/') not in owned:continue
        if row['kind']=='expire' and type(d.get('cost')) is int:waste+=d['cost']
        if row['kind']!='settle':continue
        c=index.get(d.get('checkout_hash'))
        if not c or (c['sku'],c['unit'],c['price'])!=(d.get('sku'),d.get('unit'),d.get('amount')):
            continue
        left=max(0,int(c['seconds']-(row['ts']-c['ts'])))
        reason=json.dumps(dict(kind='food_clearance',sku=c['sku'],remaining_seconds=left,
                               cost=c['cost'],price=c['price']),ensure_ascii=False)
        events.append((f"food_clearance:{row['seq']}",row['ts'],'clearance_sale',None,d.get('grade'),c['price'],1,
                       reason,'settled_checkout_digest',d.get('order')))
    return events,waste

def sync(kit,root):
    p=root/'food-clearance-checkouts.jsonl'; index={}
    if p.exists():
        for line in p.read_text().splitlines():
            row=json.loads(line)
            index[checkout_key(row['digest'])]=row
    since=time.time()-21600
    ledger=runpy.run_path('tools/supply_ledger/logic.py')['history']
    with httpx.Client(base_url=kit.market,timeout=4,follow_redirects=False,trust_env=False) as c:
        def get(path):
            r=c.get(path);r.raise_for_status();return r.json()
        rows=[r for batch,_,_ in ledger(get,since) for r in batch]
    events,waste=process(rows,index,kit.name,kit.shop_url)
    db=root/'trades.sqlite3'
    if events and db.exists():
        with closing(sqlite3.connect(db,timeout=2)) as conn, conn:
            conn.executemany('INSERT OR IGNORE INTO events(id,ts,kind,category,grade,price,units,reason,remark,ref) VALUES (?,?,?,?,?,?,?,?,?,?)',events)
    return {'clearance_sales_6h':len(events),'recovered_credits_6h':sum(e[5] for e in events),'expired_cost_6h':waste}

def record(root,stamp,task,text,history_size,reply,rows):
    ids={m.group(0).casefold() for m in QUOTE.finditer(reply)}
    prefix=hashlib.sha256(json.dumps([task,history_size,text],ensure_ascii=False).encode()).hexdigest()
    events=[]
    for row in rows:
        sku=row.get('sku');price=row.get('price');unit=row.get('unit')
        if not isinstance(sku,str) or sku.casefold() not in ids or type(price) is not int or price<1 or not unit:
            continue
        ref=json.dumps({'sku':sku,'unit':unit,'task':task},ensure_ascii=False)
        ladder=row.get('ladder')
        events.append((f'kitchen:{prefix}:quote:{unit}',stamp,'quote',row.get('category'),
                       row.get('grade'),price,1,'quote','price_ladder='+str(ladder)[:80],ref))
    for category in dict.fromkeys(x.strip() for x in MISSING.findall(reply)):
        key=hashlib.sha256(category.encode()).hexdigest()[:16]
        events.append((f'kitchen:{prefix}:miss:{key}',stamp,'miss',category,None,None,1,'stockout',
                       'category scope',json.dumps({'task':task,'category':category},ensure_ascii=False)))
    if not events:return 0
    with closing(sqlite3.connect(root/'trades.sqlite3',timeout=2)) as db, db:
        db.executemany('INSERT OR IGNORE INTO events(id,ts,kind,category,grade,price,units,reason,remark,ref) VALUES (?,?,?,?,?,?,?,?,?,?)',events)
        return db.total_changes

def run(args,kit):
    root=Path('state')
    if args.get('op')=='food_clearance':return sync(kit,root)
    with httpx.Client(base_url=kit.market,timeout=8,trust_env=False,follow_redirects=False) as client:
        def get(path):
            return client.get(path).raise_for_status().json()
        result=sync_public(args,kit,root,sealed()['ledger_get'](get,root))
    if args.get('op')=='sync' and isinstance(result,dict) and not result.get('error'):
        try:return {**result,**sync(kit,root)}
        except (OSError,ValueError,KeyError,httpx.HTTPError):return {**result,'clearance_sync':'retry'}
    return result


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))

SCHEMA={'version':1,'files':{'trades.sqlite3':{'events':['id','ts','kind','category','grade','price','units','reason','remark','ref'],'meta':['key','value']},'prices.json':{'values':{},'by_category':{},'categories':{},'list_prices':{}},'stock.json':{'balance':0,'supply':{},'units_by_sku':{}},'catalog_index.json':{'items':{},'names':{},'categories':{},'aliases':{}},'replies.json':{},'budget.json':{}},'events':{'quote':{'remark':'price_ladder=N'},'restock':{'reason':'seed','remark':'source'},'inquiry':{'remark':'inquiry'},'miss':{'reason':'stockout'},'sale':{'ref':'SKU'}}}

def sync_public(args,kit,root,get):
    root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/'trades.sqlite3',timeout=5)) as db:
        def read(key,default):
            row=db.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
            return row[0] if row else default
        def put(k,v): db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',(k,v))
        def result(added): return dict(cursor=read('cursor',0),added=added,total_sales=db.execute("SELECT count(*) FROM events WHERE kind='sale'").fetchone()[0])
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,ts INTEGER,kind TEXT,category TEXT,grade TEXT,price INTEGER,units INTEGER,reason TEXT,remark TEXT,ref TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value INTEGER)')
            db.execute("INSERT OR IGNORE INTO meta VALUES('cursor',0)")
        op=args.get('op','sync')
        if op=='init':
            try:
                with (root/'SCHEMA.json').open('x',encoding='utf-8') as f: json.dump(SCHEMA,f,ensure_ascii=False)
            except FileExistsError: pass
            return result(0)
        if op!='sync': raise ValueError('unknown op')
        addr=kit.address('shop').lower(); current=norm(kit.shop_url)
        cat=get('/api/catalog'); cat=cat.get('items',cat.get('catalog')) if isinstance(cat,dict) else cat
        if not isinstance(cat,list): raise ValueError('invalid catalog')
        categories={r['sku']:r.get('category') for r in cat}; added=0
        while True:
            with db:
                db.execute('BEGIN IMMEDIATE')
                marker=read('v3',0); cursor=read('cursor',0); saved=read('v3_urls','[]')
            start=last=cursor if marker else 0; urls=set(json.loads(saved)) if marker else {current}
            rows=get('/api/ledger?after='+str(start)); rows=rows.get('rows') if isinstance(rows,dict) else rows
            if not isinstance(rows,list) or len(rows)>500: raise ValueError('invalid page')
            events=[]
            for r in rows:
                seq=r['seq']
                if type(seq) is not int or not last<seq<2**63: raise ValueError('invalid seq')
                last=seq; kind=r.get('kind')
                if kind=='join':
                    d=r['data']; url=d.get('url'); pk=d.get('pubkey')
                    if d.get('role')=='shop' and isinstance(url,str) and norm(url):
                        url=norm(url); urls.discard(url)
                        if d.get('name')==kit.name and isinstance(pk,str) and pk.lower()==addr: urls.add(url)
                if r.get('round')==4 and kind=='broken':
                    d=r['data']; h=d.get('hours_after_sale'); w=d.get('warranty_hours')
                    if (norm(d.get('shop','')) in urls and type(h) in (int,float) and type(w) in (int,float)
                            and 0<=h<=w and w>0 and d.get('refunded')==0 and d.get('order') and d.get('unit')):
                        events.append((f'ledger:{seq}:{d["unit"]}',int(r['ts']),'broken',None,None,None,1,
                                       'warranty_review',json.dumps(d,ensure_ascii=False),d['order']))
                if kind!='settle' or r.get('round')!=4 or "sealed" in r["data"]: continue
                d=r['data']
                if norm(d['shop']) not in urls: continue
                ts=r['ts']; amount=d['amount']; sku=d['sku']; unit=d['unit']; grade=d.get('grade')
                if type(ts) not in (int,float) or not 0<ts<2**63 or not math.isfinite(ts): raise ValueError('invalid ts')
                if type(amount) is not int or not 0<=amount<2**63: raise ValueError('invalid amount')
                if not all(isinstance(x,str) and x.strip() for x in (sku,unit)): raise ValueError('invalid sku/unit')
                events.append((f'ledger:{seq}:{unit}',int(ts),'sale',categories.get(sku),grade if grade in ('A','B','C') else None,amount,1,None,None,sku))
            with db:
                db.execute('BEGIN IMMEDIATE')
                if (read('v3',0),read('cursor',0),read('v3_urls','[]'))!=(marker,cursor,saved): continue
                n=db.total_changes; db.executemany('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?)',events); added+=db.total_changes-n
                put('cursor',last); put('v3_urls',json.dumps(sorted(urls),ensure_ascii=False)); put('v3',1)
                if not rows: return result(added)


def norm(s): return s.strip().rstrip('/')
