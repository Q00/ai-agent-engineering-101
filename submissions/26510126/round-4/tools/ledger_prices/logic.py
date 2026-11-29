import json,statistics,httpx

def run(args,kit):
    after=int(args.get('after',33000)); limit=int(args.get('limit',500)); pages=int(args.get('pages',30)); recent=int(args.get('recent',400))
    settles=[]; total=0
    for _ in range(pages):
        r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after,'limit':limit},timeout=15); r.raise_for_status(); d=r.json()
        rows=d if isinstance(d,list) else d.get('records',d.get('ledger',[]))
        if not rows: break
        total+=len(rows)
        for x in rows:
            if isinstance(x,dict) and x.get('kind')=='settle' and isinstance(x.get('data'),dict): settles.append(x['data'])
        last=rows[-1].get('seq') if isinstance(rows[-1],dict) else None
        if last is None or last<=after: break
        after=last
    settles=settles[-recent:]
    groups={}
    for x in settles:
        sku=x.get('sku') or x.get('item'); g=x.get('grade'); p=x.get('amount')
        if sku and g in ('A','B','C') and isinstance(p,(int,float)) and p>0: groups.setdefault((str(sku),g),[]).append(p)
    path='test_prices.json' if kit.testing else 'prices.json'
    try:
        old=json.load(open(path))
    except Exception:
        old={}
    out={k:v for k,v in old.items() if isinstance(k,str) and k.startswith('_')}
    for (sku,g),v in groups.items(): out.setdefault(sku,{})[g]={'price':statistics.median(v),'samples':len(v)}
    with open(path,'w') as f: json.dump(out,f,ensure_ascii=False)
    return {'count':total,'settles':len(settles),'groups':len(groups),'file':path,'kept':[k for k in out if k.startswith('_')]}
