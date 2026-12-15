import sys,time,inspect
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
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
  with ThreadPoolExecutor(max_workers=2) as reads:
   chain_response=reads.submit(c.get,'/api/chain')
   inventory_response=reads.submit(c.get,'/api/inventory')
   cr,ir=chain_response.result(),inventory_response.result()
  cr.raise_for_status(); ir.raise_for_status()
  chain,inventory=cr.json(),ir.json()
 now=int(time.time())
 observed_at=int((inventory.get('observed_at') if isinstance(inventory,dict) else None) or (chain.get('observed_at') if isinstance(chain,dict) else None) or now)
 return local_stock_a2a({'args':args,'inventory':inventory,'chain':chain,'observed_at':observed_at,'now':now,'shop':kit.name,'shop_url':kit.shop_url},lambda claims:kit.sign_jwt(claims,role='shop'))
