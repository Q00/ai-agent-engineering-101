import sys,time,inspect
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))
def run(args,kit):
 import httpx
 from shop.negotiation_bridge import local_stock_a2a
 try:
  inspect.signature(local_stock_a2a).bind({},lambda claims: None)
 except (TypeError,ValueError):
  return {'defer':True}
 headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}
 with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
  cr=c.get('/api/chain'); cr.raise_for_status(); chain=cr.json()
  ir=c.get('/api/inventory'); ir.raise_for_status(); inventory=ir.json()
 now=int(time.time())
 observed_at=int((inventory.get('observed_at') if isinstance(inventory,dict) else None) or (chain.get('observed_at') if isinstance(chain,dict) else None) or now)
 return local_stock_a2a({'args':args,'inventory':inventory,'chain':chain,'observed_at':observed_at,'now':now,'shop':kit.name,'shop_url':kit.shop_url},lambda claims:kit.sign_jwt(claims,role='shop'))
