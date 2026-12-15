import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  r=c.get(kit.market+'/api/ledger?after=-3000',headers=h); data=r.json(); rows=data if isinstance(data,list) else data.get('entries',data.get('items',[])); sku=args.get('sku',''); own=[]; prices=[]
  for x in rows:
   d=x.get('data',{}); s=d.get('sku',d.get('item')); who=str(d.get('shop',''))
   if s==sku and ('kingsssik' in who.lower() or kit.shop_url in who): own.append({'ts':x.get('ts'),'kind':x.get('kind'),'data':d})
   if s==sku and x.get('kind')=='settle': prices.append(d.get('amount'))
  f=c.get(kit.market+'/api/forum',params={'since':args.get('since',0)},headers=h)
  return {'ledger_status':r.status_code,'own':own,'market_count':len(prices),'forum_status':f.status_code,'forum':f.json()}
