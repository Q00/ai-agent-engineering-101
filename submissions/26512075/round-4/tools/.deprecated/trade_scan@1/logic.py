import httpx, collections

def run(args,kit):
    n=args.get('limit',500)
    if type(n)!=int or not 1<=n<=3000: raise ValueError('invalid limit')
    with httpx.Client(timeout=30) as c:
        r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-n}); r.raise_for_status(); rows=r.json()
        s=c.get(kit.market.rstrip('/')+'/api/catalog'); s.raise_for_status(); cat=s.json()
    names={x['sku']:x.get('name') for x in cat if isinstance(x,dict) and 'sku' in x}
    counts=collections.Counter(); examples=collections.defaultdict(list); kinds=collections.Counter()
    for row in rows:
        kinds[row.get('kind','?')]+=1
        d=row.get('data') or {}
        if row.get('kind') not in ('settle','settled','sale','deal'): continue
        sku=d.get('sku') or d.get('item'); p=d.get('price') or d.get('amount')
        if isinstance(sku,str) and type(p)==int and p>0:
            counts[sku]+=1
            if len(examples[sku])<5: examples[sku].append({'price':p,'ts':row.get('ts'),'seq':row.get('seq')})
    return {'entries':len(rows),'kinds':dict(kinds),'top':[{'sku':s,'name':names.get(s),'count':v,'examples':examples[s]} for s,v in counts.most_common(25)]}