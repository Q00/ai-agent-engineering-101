def run(args,kit):
 import sys,time
 from pathlib import Path
 sys.dont_write_bytecode=True
 sys.path.insert(0,str(Path.cwd()))
 import httpx
 from shop.negotiation_bridge import local_conversion_campaign
 with httpx.Client(base_url=kit.market,timeout=15) as c:
  ir=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'})
  observed_at=int(time.time())
  ir.raise_for_status()
  inventory=ir.json()
  cr=c.get('/api/chain',headers={'Accept':'application/json'})
  cr.raise_for_status()
  chain=cr.json()
 return local_conversion_campaign({'inventory':inventory,'chain':chain,'observed_at':observed_at,'now':int(time.time()),'sku':args['sku'],'card_url':kit.shop_url.rstrip('/')+'/.well-known/agent-card.json'})
