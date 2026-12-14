import httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/catalog',timeout=20); r.raise_for_status(); x=r.json()
    rows=x.get('products',x.get('items',[])) if isinstance(x,dict) else x
    hits=[]
    for p in rows:
        name=str(p.get('name',''))
        if any(w in name.lower() for w in ('커피믹스','카누','인스턴트커피')):
            hits.append(p)
    return {'matches':hits,'count':len(hits),'catalog_count':len(rows)}
