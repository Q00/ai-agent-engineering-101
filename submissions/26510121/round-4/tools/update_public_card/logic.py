import sys,time,json
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))
def run(args,kit):
 import httpx
 from shop.presence import PUBLIC_CARD_NAME,SHOP_CARD_SKILLS,PublicItem,card_description
 now=int(time.time())
 from shop.negotiation_bridge import local_public_prices, public_card_units
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
 r.raise_for_status()
 now=int(time.time())
 body=r.json()
 units=public_card_units(body,now)
 active_prices=local_public_prices(dict(body,units=units),now)
 groups={}
 for row in units:
  sku=row['sku']
  if sku not in groups:
   groups[sku]=[row['name'],0]
  groups[sku][1]+=1
 items=[PublicItem(sku=s,name=v[0],quantity=v[1],observed_at=now,valid_until=now+30,inventory_ref='official:/api/inventory') for s,v in groups.items()]
 card={'name':PUBLIC_CARD_NAME,'description':card_description(items,now,active_prices=active_prices),'url':kit.shop_url,'version':'1','skills':SHOP_CARD_SKILLS}
 Path('card.json').write_text(json.dumps(card,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return card
