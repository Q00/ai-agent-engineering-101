import httpx

def run(args, kit):
    op=args.get('op')
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
    try:
        h={'accept':'application/json'}
        if op=='inventory': h['authorization']='Bearer '+kit.token('shop')
        if op in paths:
            r=httpx.get(kit.market.rstrip('/')+paths[op],headers=h,timeout=30)
        elif op=='quote':
            h['authorization']='Bearer '+kit.token('shop')
            r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers=h,json={'sku':args.get('sku'),'qty':args.get('qty')},timeout=30)
        elif op=='pay':
            q=args.get('quote') or {}; p=q.get('pay') or {}
            tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
            h['authorization']='Bearer '+kit.token('shop')
            r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers=h,json={'quote':q,'tx_hash':tx},timeout=90)
            return {'ok':r.is_success,'status':r.status_code,'body':r.json() if r.content else None,'tx_hash':tx}
        else: return {'ok':False,'error':'invalid_op'}
        try: body=r.json()
        except Exception: body=r.text
        return {'ok':r.is_success,'status':r.status_code,'body':body}
    except Exception as e:
        return {'ok':False,'error':type(e).__name__,'detail':str(e)}
