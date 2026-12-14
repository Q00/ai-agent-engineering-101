import httpx,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    try:
        out={}
        for path in ('catalog','demand','restock','supply-prices'):
            r=httpx.get(kit.market+'/api/'+path,timeout=15); r.raise_for_status(); out[path]=r.json()
        c=out['catalog']; c=c.get('catalog',c.get('items')) if isinstance(c,dict) else c
        d=out['demand']; terms=('치약','칫솔','세탁세제','주방세제')
        hits=[x for x in c if any(t in str(x.get('name','')) for t in terms)]
        cats=set(x.get('category') for x in hits)
        return {'items':hits[:40],'demand':[x for x in d if x.get('category') in cats], 'restock':out['restock'],'surge':out['supply-prices']}
    except Exception as e: return {'error':str(e)}
