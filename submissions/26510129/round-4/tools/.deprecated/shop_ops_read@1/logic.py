import httpx,json,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market
 paths=['/api/catalog','/api/demand','/api/restock','/api/supply-prices','/api/inventory']
 out={}
 with httpx.Client(timeout=15) as c:
  for p in paths:
   r=c.get(b+p,headers=h); out[p]=r.json()
 inv=out['/api/inventory']; units=inv.get('units',[])
 stock=sum(1 for _ in units); value=sum(int(u.get('cost',0)) for u in units)
 status={'updated':int(time.time()),'shop_wallet':kit.address('shop'),'wallet_credits':inv.get('balance'),'stock_units':stock,'stock_value_at_cost':value,'sales_today':0,'revenue_today':0,'top_needs':out['/api/demand'],'unmet_requests':[],'last_actions':['카탈로그·수요·재고 확인']}
 open('app/status.json','w').write(json.dumps(status,ensure_ascii=False))
 return out
