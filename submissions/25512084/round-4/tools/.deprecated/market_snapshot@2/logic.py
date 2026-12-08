import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','supply_prices':'/api/supply-prices','inventory':'/api/inventory'}
    selected=args.get('items',['demand','restock','supply_prices','inventory'])
    out={}
    with httpx.Client(timeout=20) as c:
      for k in selected:
        if k not in paths: continue
        headers={'authorization':'Bearer '+kit.token('shop')} if k=='inventory' else {}
        try:
          r=c.get(base+paths[k],headers=headers)
          try: body=r.json()
          except: body=r.text
          out[k]={'status':r.status_code,'body':body}
        except Exception as e: out[k]={'error':str(e)}
    return out
