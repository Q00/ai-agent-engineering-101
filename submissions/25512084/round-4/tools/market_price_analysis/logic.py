import httpx,statistics

def run(args,kit):
 n=max(20,min(int(args.get('count',200)),200));base=kit.market.rstrip('/')
 with httpx.Client(timeout=20) as c:
  r=c.get(base+'/api/ledger',params={'after':-n});r.raise_for_status();ledger=r.json()
 prices={}
 for e in ledger if isinstance(ledger,list) else []:
  if not isinstance(e,dict) or 'settle' not in str(e.get('kind','')).lower():continue
  d=e.get('data') or {};sku=d.get('sku') or d.get('item');amount=d.get('amount')
  if isinstance(sku,str) and isinstance(amount,(int,float)) and amount>0:prices.setdefault(sku,[]).append(int(amount))
 out=[]
 for x in args.get('items',[]):
  sku=str(x.get('sku',''));listed=int(x.get('list_price',0) or 0);cost=int(x.get('cost',0) or 0);sample=prices.get(sku,[])
  target=min(listed,int(statistics.median(sample)*0.98)) if listed>0 and len(sample)>=2 else listed
  floor=cost+211
  price=max(floor,target) if listed>0 else 0
  profit=price-price//100-210-cost
  out.append({'sku':sku,'price':price,'sample_count':len(sample),'median_settlement_amount':int(statistics.median(sample)) if sample else None,'estimated_net_profit':profit,'profitable':profit>0,'source':'data.amount' if sample else 'list_price'})
 return {'ledger_entries':len(ledger) if isinstance(ledger,list) else 0,'prices':out}
