import os, json, time, hashlib, httpx

CACHE='adaptive_price_cache.json'
LOCK=CACHE+'.lock'

def _reject(reason):
    return {'state':'rejected','reason':reason}

def _get(url, params, kit):
    headers={'accept':'application/json'}
    tok=kit.token('shop')
    if tok: headers['authorization']='Bearer '+tok
    r=httpx.get(url, params=params, headers=headers, timeout=kit.testing and 5 or 20)
    if r.status_code != 200: raise ValueError('http')
    return r.json()

def _num(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool)

def run(args, kit):
    if kit.testing:
        return _reject('testing')
    if not isinstance(args,dict): return _reject('args')
    bounds=args.get('bounds')
    ledger=args.get('ledger')
    if not isinstance(bounds,dict) or not isinstance(ledger,dict): return _reject('schema')
    skus=bounds.get('skus')
    if not isinstance(skus,list) or not skus or any(not isinstance(s,str) or not s for s in skus): return _reject('skus')
    url=ledger.get('url')
    params=ledger.get('params',{})
    if not isinstance(url,str) or not url.startswith(kit.market) or not isinstance(params,dict): return _reject('ledger')
    now=args.get('now',int(time.time()))
    if not isinstance(now,int): return _reject('time')
    try:
        b=_get(kit.market+'/api/bounds',{},kit)
        rows=_get(url,params,kit)
    except Exception:
        return _reject('fetch')
    if not isinstance(rows,list):
        if isinstance(rows,dict): rows=rows.get('data',rows.get('rows'))
    if not isinstance(rows,list): return _reject('rows')
    out={}
    for sku in skus:
        vals=[]; seqs=[]; prev=None
        for row in rows:
            if not isinstance(row,dict) or row.get('sku')!=sku: continue
            if row.get('currency') not in ('credits','tOKRW'): continue
            p=row.get('paid_price',row.get('price',row.get('amount')))
            if not _num(p) or p<=0: continue
            ts=row.get('settled_at',row.get('event_time',row.get('ts')))
            if not isinstance(ts,(int,float)) or ts>now: continue
            vals.append(float(p));
            if isinstance(row.get('seq'),int): seqs.append(row['seq'])
            if isinstance(row.get('prev'),int): prev=row['prev']
        if not vals: continue
        vals.sort()
        median=vals[len(vals)//2]
        floor=b.get('floor',{}).get(sku) if isinstance(b,dict) and isinstance(b.get('floor'),dict) else None
        ceiling=b.get('ceiling',{}).get(sku) if isinstance(b,dict) and isinstance(b.get('ceiling'),dict) else None
        price=median
        if _num(floor): price=max(price,float(floor))
        if _num(ceiling): price=min(price,float(ceiling))
        out[sku]={'price':int(round(price)),'n':len(vals),'median':median,'seq_max':max(seqs) if seqs else None}
    if not out: return _reject('no_evidence')
    result={'state':'ok','prices':out,'as_of':now,'evidence_fetched_at':int(time.time()),'fresh':True}
    raw=json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    result['cache_sha256']=hashlib.sha256(raw).hexdigest()
    try:
        with open(LOCK,'x') as f: f.write(str(os.getpid()))
        with open(CACHE+'.tmp','wb') as f: f.write(json.dumps(result,ensure_ascii=False).encode()); f.flush(); os.fsync(f.fileno())
        os.replace(CACHE+'.tmp',CACHE)
    except FileExistsError: return _reject('busy')
    except Exception: return _reject('cache')
    finally:
        try: os.unlink(LOCK)
        except OSError: pass
    return result
