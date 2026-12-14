import httpx,json,os
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=15) as c:
  r=c.get(kit.market+'/api/inventory',headers=h);r.raise_for_status();inv=r.json()
  r=c.get(kit.market+'/api/restock');r.raise_for_status();now=r.json()['now']
 units=inv.get('units',[]) or [];unmet=0
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f:unmet=sum(1 for _ in f)
 except FileNotFoundError:pass
 val=sum(int(x.get('cost',0) or 0) for x in units)
 st={'updated':now,'shop_wallet':kit.address('shop'),'wallet_credits':inv.get('balance'),'stock_units':len(units),'stock_value_at_cost':val,'sales_today':None,'revenue_today':None,'top_needs':['채소','계란','국수','요거트','우유','두부'],'unmet_requests':unmet,'last_actions':args.get('last_actions',[])}
 os.makedirs('app',exist_ok=True)
 with open('app/status.json','w',encoding='utf-8') as f:json.dump(st,f,ensure_ascii=False)
 return {'written':True,'units':len(units),'value':val,'balance':inv.get('balance')}
