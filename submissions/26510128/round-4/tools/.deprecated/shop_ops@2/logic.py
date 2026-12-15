import httpx

def req(method, url, headers=None, json=None):
    r=httpx.request(method,url,headers=headers,json=json,timeout=20)
    try: b=r.json()
    except: b=r.text
    return {'status':r.status_code,'body':b}

def run(args, kit):
    op=args.get('op'); base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    paths={
      'inventory':[('GET','/api/shop/inventory'),('GET','/api/inventory')],
      'balance':[('GET','/api/shop/balance'),('GET','/api/balance')],
      'chain':[('GET','/api/chain')]
    }
    if op=='supply_quote':
        return req('POST',base+'/api/supply',h,{'sku':args['sku'],'qty':args['qty']})
    for method,path in paths.get(op,[]):
        x=req(method,base+path,h if op!='chain' else None)
        if x['status']!=404: return x
    return {'error':'unsupported op'}
