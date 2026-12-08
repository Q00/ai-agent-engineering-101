import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','supply_prices':'/api/supply-prices','inventory':'/api/inventory'}
    out={}
    with httpx.Client(timeout=20) as c:
      for k,p in paths.items():
        try:
          r=c.get(base+p,headers=headers if k=='inventory' else {})
          try: body=r.json()
          except: body=r.text
          out[k]={'status':r.status_code,'body':body}
        except Exception as e: out[k]={'error':str(e)}
    return out
