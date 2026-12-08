import httpx,json,math

def run(args,kit):
    with httpx.Client(timeout=20) as c:
        r=c.get(kit.market+'/api/catalog')
        data=r.json()
    cat=data if isinstance(data,list) else data.get('catalog',[])
    policy={}
    for x in cat:
        sku=x.get('sku'); lp=x.get('list_price')
        if sku and lp:
            policy[sku]=math.ceil(float(lp)*0.75)
    open('policy.json','w').write(json.dumps(policy,ensure_ascii=False))
    return {'written':len(policy)}
