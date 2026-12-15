import httpx
from collections import defaultdict
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=20) as c:
  inv=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h).json()
  led=c.get(kit.market.rstrip('/')+'/api/ledger',headers=h).json()
  groups={}
  for u in inv.get('units',[]):
   s=u['sku']; g=groups.setdefault(s,{'name':u['name'],'category':u['category'],'list_price':u['list_price'],'qty':0,'costs':[],'grades':[],'expiry':[]}); g['qty']+=1; g['costs'].append(u['cost']); g['grades'].append(u['grade']); g['expiry'].append(u.get('expires_at'))
  if isinstance(led,list):
   mine=[x for x in led if kit.name.lower() in str(x).lower()]
   ledger={'count':len(led),'mine':mine[-30:]}
  else: ledger=led
  return {'balance':inv.get('balance'),'restock':inv.get('restock'),'inventory':groups,'ledger':ledger}