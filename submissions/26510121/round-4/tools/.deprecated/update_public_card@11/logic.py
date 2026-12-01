import sys,time,json
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))
def run(args,kit):
 import httpx
 from shop.presence import PUBLIC_CARD_NAME,PublicItem,card_description
 now=int(time.time())
 if kit.testing:
  body={'units':[{'unit':'u1','sku':'G3314c8d9','name':'스파게티','expires_at':now+100}]}
  active_prices=[{'sku':'G3314c8d9','grade':'B','price':3346,'valid_until':now+100}]
 else:
  from shop.negotiation_bridge import local_public_prices
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); body=r.json()
  active_prices=[p for p in local_public_prices(body,now) if isinstance(p,dict) and isinstance(p.get('valid_until'),(int,float)) and p['valid_until']>now]
 groups={}
 units=body.get('units',[])
 if not units:
  for s in body.get('skus',[]):
   sku=s.get('sku'); qty=s.get('quantity',0); grades=s.get('grades',{})
   if isinstance(sku,str) and isinstance(qty,int) and qty>0:
    groups[sku]=[sku,qty]
 else:
  for u in units:
   sku=u.get('sku'); name=u.get('name'); exp=u.get('expires_at')
   if not isinstance(sku,str) or not isinstance(name,str) or not u.get('unit') or (exp is not None and exp<=now): continue
   if sku not in groups: groups[sku]=[name,0]
   groups[sku][1]+=1
 items=[PublicItem(sku=s,name=v[0],quantity=v[1],observed_at=now,valid_until=now+30,inventory_ref='official:/api/inventory') for s,v in groups.items()]
 card={'name':PUBLIC_CARD_NAME,'description':card_description(items,now,active_prices=active_prices),'url':kit.shop_url,'version':'1'}
 Path('card.json').write_text(json.dumps(card,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return card
