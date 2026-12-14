import httpx,collections,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    try:
        out={}
        for p in ('ledger','catalog','forum?role=buyer','restock'):
            r=httpx.get(kit.market+'/api/'+p,timeout=35); r.raise_for_status(); out[p]=r.json()
        ledger=out['ledger']; catalog=out['catalog']
        if not isinstance(ledger,list): return {'error':'unexpected ledger shape'}
        if isinstance(catalog,dict): catalog=catalog.get('catalog',catalog.get('items',[]))
        recent=ledger[-5000:]; counts=collections.Counter(x.get('kind') for x in recent)
        samples={k:[x for x in recent if x.get('kind')==k][-8:] for k in counts if any(s in str(k).lower() for s in ('order','settle','sale'))}
        return {'counts':dict(counts),'samples':samples,'catalog':catalog,'forum':out['forum?role=buyer'],'restock':out['restock']}
    except Exception as e: return {'error':str(e)}
