import httpx

def run(args,kit):
 sku=str(args.get('sku',''))
 if not sku: return {'error':'sku_required'}
 r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':1},timeout=10)
 try: body=r.json()
 except Exception: body=r.text[:1000]
 return {'status':r.status_code,'body':body}
