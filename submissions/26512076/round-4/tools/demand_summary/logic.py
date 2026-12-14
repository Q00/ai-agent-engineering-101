import httpx,json

def trim(x,n):
    if isinstance(x,list): return {'count':len(x),'sample':x[:n]}
    if isinstance(x,dict): return {k:trim(v,n) if isinstance(v,(list,dict)) else v for k,v in x.items()}
    return x

def candidates(demand,catalog,n):
    ds=demand if isinstance(demand,list) else demand.get('demand',[])
    cs=catalog if isinstance(catalog,list) else catalog.get('catalog',[])
    lookup={x.get('category'):x for x in ds if isinstance(x,dict)}
    rows=[{'item':x,'category_demand':lookup[x.get('category')]} for x in cs if isinstance(x,dict) and x.get('kind')=='goods' and x.get('category') in lookup and any(z in x.get('category','') for z in ['생활용품','주방용품']) and isinstance(x.get('list_price'),int) and 3000<=x['list_price']<=30000]
    rows.sort(key=lambda r:r['item']['list_price'])
    return {'candidate_count':len(rows),'candidates':rows[:n], 'note':'목록 가격은 입고 견적과 판매 실적이 아니며 수익성을 입증하지 않습니다.'}

def run(args,kit):
    out={}
    with httpx.Client(timeout=12) as c:
        for p in ['/api/demand','/api/supply-prices','/api/catalog','/api/restock']:
            r=c.get(kit.market+p); r.raise_for_status(); out[p]=r.json()
    n=max(1,min(30,int(args.get('limit',5))))
    if args.get('op')=='candidates':
        result=candidates(out['/api/demand'],out['/api/catalog'],n); result['restock']=out['/api/restock']; return json.dumps(result,ensure_ascii=True)
    return json.dumps({p:{'status':200,'data':trim(x,n)} for p,x in out.items()},ensure_ascii=True)
