import httpx

def run(args, kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
 b=r.json()
 if r.status_code!=200: return {'status':r.status_code,'body':b}
 units=[{k:u.get(k) for k in ('unit','sku','name','cost','grade','expires_at','list_price')} for u in b.get('units',[])]
 return {'status':r.status_code,'balance':b.get('balance'),'restock':b.get('restock'),'storage_due_with_next_lot':b.get('storage_due_with_next_lot'),'units':units}
