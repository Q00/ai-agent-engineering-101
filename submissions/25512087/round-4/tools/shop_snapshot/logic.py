import httpx

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  inv=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h).json()
  led=c.get(kit.market.rstrip('/')+'/api/ledger',headers=h).json()
  groups={}
  for u in inv.get('units',[]):
   s=u['sku']; g=groups.setdefault(s,{'name':u['name'],'category':u['category'],'list_price':u['list_price'],'qty':0,'costs':[],'grades':[],'expiry':[]}); g['qty']+=1; g['costs'].append(u['cost']); g['grades'].append(u['grade']); g['expiry'].append(u.get('expires_at'))
  if isinstance(led,list):
   mine=[x for x in led if kit.name.lower() in str(x).lower()]; ledger={'count':len(led),'mine':mine[-30:]}
  else: ledger=led
  if args.get('summary'):
   try:
    r=c.get(kit.market.rstrip('/')+'/api/talks',headers=h); talks=r.json() if r.status_code==200 else {'status':r.status_code}
    if isinstance(talks,list): talks=[x for x in talks if kit.name.lower() in str(x).lower()][-30:]
   except Exception as e: talks={'error':str(e)}
   return {'balance':inv.get('balance'),'restock':inv.get('restock'),'sku_count':len(groups),'unit_count':sum(x['qty'] for x in groups.values()),'stock_cost':sum(sum(x['costs']) for x in groups.values()),'ledger':ledger,'talks':talks}
  return {'balance':inv.get('balance'),'restock':inv.get('restock'),'inventory':groups,'ledger':ledger}