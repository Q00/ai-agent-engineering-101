import httpx

def req(method,url,headers=None,json=None):
    r=httpx.request(method,url,headers=headers,json=json,timeout=20)
    try: b=r.json()
    except: b=r.text
    return {'status':r.status_code,'body':b}

def run(args,kit):
    op=args.get('op'); base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
    if op=='supply_quote':
        return req('POST',base+'/api/supply',h,{'sku':args['sku'],'qty':args['qty']})
    paths={
      'inventory':['/api/shop/inventory','/api/inventory'],
      'balance':['/api/shop/balance','/api/shop/wallet','/api/wallet','/api/balance'],
      'chain':['/api/chain']}
    if op not in paths: return {'error':'unsupported op'}
    last=None
    for path in paths[op]:
        x=req('GET',base+path,h if op!='chain' else None); last=x
        if x['status']!=404: return x
    return last
