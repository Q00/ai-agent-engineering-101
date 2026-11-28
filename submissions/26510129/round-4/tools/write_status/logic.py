import httpx,json,os,datetime
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=15) as c:
  r=c.get(kit.market+'/api/inventory',headers=h);r.raise_for_status();inv=r.json()
  r=c.get(kit.market+'/api/restock');r.raise_for_status();now=r.json()['now']
 units=inv.get('units',[]) or [];sales=[]
 try:
  with open('logs/sales.jsonl',encoding='utf-8') as f:sales=[json.loads(x) for x in f if x.strip()]
 except FileNotFoundError:pass
 day=int((now+32400)//86400); today=[x for x in sales if int((x['ts']+32400)//86400)==day]
 val=sum(int(x.get('cost',0) or 0) for x in units);bal=inv.get('balance')
 st={'updated':now,'shop_wallet':kit.address('shop'),'wallet_credits':bal,'stock_units':len(units),'stock_value_at_cost':val,'sales_today':len(today),'revenue_today':sum(x.get('price') or 0 for x in today),'cash_vs_start':bal-5000000 if bal is not None else None,'last_actions':args.get('last_actions',[])}
 if not kit.testing:
  os.makedirs('app',exist_ok=True)
  with open('app/status.json','w',encoding='utf-8') as f:json.dump(st,f,ensure_ascii=False)
 return st
