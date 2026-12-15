import httpx

def run(args, kit):
    op=args.get('op'); base=kit.market; token=kit.token('shop'); h={'authorization':'Bearer '+token}
    if op=='inventory': r=httpx.get(base+'/api/inventory',headers=h,timeout=20)
    elif op=='balance': r=httpx.get(base+'/api/balance',headers=h,timeout=20)
    elif op=='chain': r=httpx.get(base+'/api/chain',timeout=20)
    elif op=='supply_quote':
        r=httpx.post(base+'/api/supply',headers=h,json={'sku':args['sku'],'qty':args['qty']},timeout=20)
    else: return {'error':'unsupported op'}
    try: body=r.json()
    except: body=r.text
    return {'status':r.status_code,'body':body}
